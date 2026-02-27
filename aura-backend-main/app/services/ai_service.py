import uuid
import asyncio
from datetime import datetime, timezone, timedelta
from sqlmodel import Session
from google import genai
from google.genai import types

from app.models.job import Job, JobStatus, JOB_TIMEOUTS, ErrorCategory
from app.core.db import engine
from app.core.config import settings
from app.services.s3_service import upload_to_s3
from app.services.music_service import remove_audio_from_video
from app.core.credits import refund_credits
from app.core.retry import async_retry, calculate_backoff_delay
from app.core.logging import get_logger

logger = get_logger(__name__)

# Quality threshold for accepting results
MIN_QUALITY_SCORE = 70


client = genai.Client(api_key=settings.GOOGLE_API_KEY).aio


async def rank_image_variants(variants: list, style: str, original_image_bytes: bytes) -> list:
    """
    Use Gemini to rank image variants by quality and style adherence.
    Returns variants sorted by best to worst.
    """
    ranking_prompt = f"""You are an expert photo editor evaluating AI-enhanced images.

TASK: Rank these {len(variants)} enhanced image variants from BEST to WORST based on:

1. Style Adherence (40%): How well does it match the "{style}" aesthetic?
2. Background Quality (30%): Is the background well-composed, professional, and polished?
3. Technical Quality (20%): Sharpness, lighting, color balance, depth of field
4. Subject Preservation (10%): Did it maintain the person's identity and natural appearance?

CRITICAL: The human subject should look identical to the original. Penalize any face/body modifications.

Return ONLY a JSON array with rankings (no other text):
[
  {{"variant_index": 0, "score": 95, "reason": "Perfect style match with excellent background"}},
  {{"variant_index": 2, "score": 88, "reason": "Good composition but slightly over-processed"}},
  ...
]

Score from 0-100. Order by score descending (best first)."""

    try:
        # Create content parts with original + all variants
        content_parts = [
            types.Part.from_text(text="ORIGINAL IMAGE:"),
            types.Part.from_bytes(data=original_image_bytes, mime_type="image/jpeg")
        ]
        
        for i, variant in enumerate(variants):
            content_parts.append(types.Part.from_text(text=f"\nVARIANT {i}:"))
            content_parts.append(types.Part.from_bytes(data=variant["image_bytes"], mime_type="image/png"))
        
        content_parts.append(types.Part.from_text(text=f"\n\n{ranking_prompt}"))
        
        # Call Gemini for ranking
        response = await client.models.generate_content(
            model="gemini-2.0-flash-exp",  # Use fast model for evaluation
            contents=content_parts,
            config=types.GenerateContentConfig(
                temperature=0.3,  # Lower temperature for consistent evaluation
                response_mime_type="application/json"
            )
        )
        
        if not response.text:
            raise Exception("No ranking response from AI")
        
        # Parse JSON response
        import json
        rankings = json.loads(response.text)
        
        # Sort variants by ranking order with quality scores
        ranked_variants = []
        for ranking in rankings:
            variant_idx = ranking["variant_index"]
            quality_score = ranking.get("score", 0)
            # Find matching variant
            for variant in variants:
                if variant["index"] == variant_idx:
                    variant["quality_score"] = quality_score  # Add quality score
                    ranked_variants.append(variant)
                    break
        
        print(f"AI Ranking complete: {len(ranked_variants)} variants ranked")
        return ranked_variants
        
    except Exception as e:
        print(f"Ranking error: {e}. Falling back to original order.")
        # Fallback: return variants in original order
        return variants


async def generate_nano_variants(job_id: uuid.UUID, image_bytes: bytes):
    with Session(engine) as db:
        job = db.get(Job, job_id)
        if not job: return
        
        # Set timeout tracking
        now = datetime.now(timezone.utc)
        job.status = JobStatus.PROCESSING
        job.started_at = now
        job.timeout_at = now + timedelta(seconds=JOB_TIMEOUTS["photo"])
        db.commit()

        try:
            selected_style = job.style

            core_instructions = f"""
            INSTRUCTION: Enhance the environment of this photo to match a "{selected_style}" style.
            
            STRICT CONSTRAINTS (DO NOT VIOLATE):
            - DO NOT modify the human subject in any way.
            - NO face retouching, skin smoothing, or body reshaping.
            - The person's identity and features must remain 100% identical to the original.
            
            ENVIRONMENTAL ENHANCEMENTS ONLY:
            - Reimagine the background, lighting, and color balance to reflect a high-end "{selected_style}" aesthetic.
            - Improve depth of field and remove background clutter.
            - Apply professional editorial polish to the scene while keeping the subject grounded and realistic.
            """

            async def generate_single_variant(index: int):
                # Using the Gemini 2.5 Flash Image (Nano Banana) model
                return await client.models.generate_content(
                    model="gemini-2.5-flash-image",
                    contents=[
                        # Provide the original image as the first part (the context)
                        types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
                        # Provide the text instructions as the second part
                        types.Part.from_text(text=core_instructions)
                    ],
                    config=types.GenerateContentConfig(
                        candidate_count=1,
                        response_modalities=["IMAGE"]
                    )
                )

            # Fire 4 parallel requests for speed and variety
            tasks = [generate_single_variant(i) for i in range(4)]
            responses = await asyncio.gather(*tasks)

            # --- S3 Upload and collect variant data ---
            variants = []  # List of {url, image_bytes, index}
            for i, response in enumerate(responses):
                if not response.candidates or not response.candidates[0].content.parts:
                    continue

                for part in response.candidates[0].content.parts:
                    if part.inline_data:
                        file_path = f"jobs/{job_id}/variant_{i}.png"
                        s3_url = await upload_to_s3(part.inline_data.data, file_path, "image/png")
                        variants.append({
                            "url": s3_url,
                            "image_bytes": part.inline_data.data,
                            "index": i
                        })

            if not variants:
                raise Exception("No valid variants generated")

            # --- AI Ranking using Gemini Vision ---
            print(f"Ranking {len(variants)} variants using AI...")
            ranked_variants = await rank_image_variants(variants, selected_style, image_bytes)
            
            # Keep top 2-3 variants (minimum 2, maximum 3)
            top_count = min(3, max(2, len(ranked_variants)))
            top_variants = ranked_variants[:top_count]
            
            # Check quality scores - retry if all variants are below threshold
            quality_scores = [v.get("quality_score", 0) for v in top_variants]
            avg_quality = sum(quality_scores) / len(quality_scores) if quality_scores else 0
            
            print(f"📊 Quality Scores: {quality_scores} | Average: {avg_quality:.1f}/100")
            
            if avg_quality < MIN_QUALITY_SCORE and job.retry_count < job.max_retries:
                # Quality too low - trigger retry
                print(f"⚠️ Quality below threshold ({avg_quality:.1f} < {MIN_QUALITY_SCORE}). Retry {job.retry_count + 1}/{job.max_retries}")
                
                job.retry_count += 1
                job.last_retry_at = datetime.now(timezone.utc)
                job.status = JobStatus.PENDING
                job.error_category = ErrorCategory.QUALITY_ERROR
                db.add(job)
                db.commit()
                
                # Retry with exponential backoff
                delay = calculate_backoff_delay(job.retry_count)
                await asyncio.sleep(delay)
                
                # Recursive retry (will use same job_id)
                await generate_nano_variants(job_id, image_bytes)
                return
            
            # Structure output with ranking and quality metadata
            structured_outputs = []
            for rank_position, variant in enumerate(top_variants, start=1):
                output_data = {
                    "url": variant["url"],
                    "type": "image",
                    "index": variant["index"],
                    "rank": rank_position,
                    "quality_score": variant.get("quality_score", 0),
                    "duration": None,
                    "variant": None
                }
                structured_outputs.append(output_data)
            
            # Check if job is still PROCESSING (not timed out by monitor)
            db.refresh(job)
            if job.status != JobStatus.PROCESSING:
                print(f"Job {job_id} already marked as {job.status} - skipping completion")
                return
            
            job.output_urls = structured_outputs
            job.status = JobStatus.COMPLETED
            print(f"✅ Job completed with {len(structured_outputs)} ranked variants (Quality: {avg_quality:.1f}/100)")
            logger.info(
                "Photo enhancement completed",
                job_id=job_id,
                user_id=job.user_id,
                variant_count=len(structured_outputs),
                avg_quality=avg_quality,
                retry_count=job.retry_count
            )

        except Exception as e:
            error_msg = str(e).lower()
            
            # Categorize error type
            if "quota" in error_msg or "rate limit" in error_msg:
                error_category = ErrorCategory.SYSTEM_ERROR
                user_message = "Our AI service is temporarily busy. Your credits have been refunded. Please try again in a moment."
            elif "api key" in error_msg or "authentication" in error_msg:
                error_category = ErrorCategory.SYSTEM_ERROR
                user_message = "Video generation service authentication failed. Please contact support."
            elif "invalid" in error_msg or "unsupported" in error_msg:
                error_category = ErrorCategory.USER_ERROR
                user_message = "Invalid image format. Please upload a valid JPEG or PNG image."
            elif "timeout" in error_msg:
                error_category = ErrorCategory.TIMEOUT_ERROR
                user_message = "Image processing timed out. Your credits have been refunded. Please try again."
            else:
                error_category = ErrorCategory.SYSTEM_ERROR
                user_message = "Image processing failed. Your credits have been refunded. Please try again."
            
            logger.error(
                "Photo enhancement failed",
                job_id=job_id,
                user_id=job.user_id,
                error_category=error_category.value,
                exception=e,
                retry_count=job.retry_count
            )
            
            db.refresh(job)
            if job.status != JobStatus.PROCESSING:
                print(f"Job {job_id} already handled - skipping error handling")
                return
            
            # Check if we should retry (not for user errors)
            if error_category != ErrorCategory.USER_ERROR and job.retry_count < job.max_retries:
                logger.warning(
                    f"Retrying job due to {error_category.value}",
                    job_id=job_id,
                    user_id=job.user_id,
                    attempt=job.retry_count + 1,
                    max_retries=job.max_retries
                )
                job.retry_count += 1
                job.last_retry_at = datetime.now(timezone.utc)
                job.status = JobStatus.PENDING
                db.add(job)
                db.commit()
                
                # Retry with exponential backoff
                delay = calculate_backoff_delay(job.retry_count)
                await asyncio.sleep(delay)
                await generate_nano_variants(job_id, image_bytes)
                return
            
            # Max retries exceeded or user error - mark as failed
            job.status = JobStatus.FAILED
            job.error_message = user_message
            job.error_category = error_category
            
            # Refund credits based on error category
            try:
                refund_credits(
                    db, 
                    job.user_id, 
                    job.id, 
                    "photo", 
                    error_category=error_category,
                    description=f"Photo enhancement failed: {error_category.value}"
                )
                if error_category != ErrorCategory.USER_ERROR:
                    logger.info("Credits refunded", job_id=job_id, user_id=job.user_id)
            except Exception as refund_error:
                logger.error("Credit refund failed", job_id=job_id, exception=refund_error)
        
        db.add(job)
        db.commit()






async def generate_veo_reel(job_id: uuid.UUID, image_bytes: bytes):
    # Capture necessary data BEFORE session closes
    with Session(engine) as db:
        job = db.get(Job, job_id)
        if not job: return
        
        # ✅ Store these values while session is still open
        user_id = job.user_id
        initial_retry_count = job.retry_count
        
        # Set timeout tracking
        now = datetime.now(timezone.utc)
        job.status = JobStatus.PROCESSING
        job.started_at = now
        job.timeout_at = now + timedelta(seconds=JOB_TIMEOUTS["video"])
        db.commit()

    try:
        # Start 2 separate video generation operations
        operations = []
        for i in range(2):
            operation = await client.models.generate_videos(
                model="veo-3.1-generate-preview",
                prompt="Animate this image with natural cinematic motion. Maintain subject identity.",
                image=types.Image(
                    image_bytes=image_bytes,
                    mime_type="image/jpeg"
                ),
                config=types.GenerateVideosConfig(
                    aspect_ratio="9:16",
                )
            )
            operations.append(operation)
            print(f"Veo 3.1 Job {i+1} Started: {operation.name}")

        # Poll all operations until complete
        while any(not op.done for op in operations):
            await asyncio.sleep(10)
            # Refresh all operations
            operations = [await client.operations.get(op) for op in operations]
            completed = sum(1 for op in operations if op.done)
            print(f"Progress: {completed}/2 videos completed")

        # Download and upload all videos with structured metadata
        final_outputs = []
        variant_labels = ["A", "B"]
        
        for i, operation in enumerate(operations):
            if operation.response and operation.response.generated_videos:
                vid_sample = operation.response.generated_videos[0]
                
                # Download video with audio
                video_data = await client.files.download(file=vid_sample.video)
                
                # Remove audio from the video
                print(f"Removing audio from video {i+1}...")
                silent_video_data = await remove_audio_from_video(video_data)
                
                # Upload silent video to S3
                file_path = f"jobs/{job_id}/reel_variant_{variant_labels[i]}.mp4"
                video_url = await upload_to_s3(silent_video_data, file_path, "video/mp4")
                
                # Structure output with metadata
                output_data = {
                    "url": video_url,
                    "type": "video",
                    "index": i,
                    "variant": variant_labels[i],
                    "duration": 8.0,  # Veo generates ~8 second videos
                    "rank": None
                }
                final_outputs.append(output_data)
                print(f"Silent video {variant_labels[i]} uploaded successfully")
        
        # Update job with structured video outputs
        with Session(engine) as db:
            job = db.get(Job, job_id)
            if not job:
                return
            
            # Check if job is still PROCESSING (not timed out by monitor)
            if job.status != JobStatus.PROCESSING:
                print(f"Job {job_id} already marked as {job.status} - skipping completion")
                return
            
            job.output_urls = final_outputs
            job.status = JobStatus.COMPLETED
            db.commit()
            print(f"Job completed with {len(final_outputs)} reel variants")
            logger.info(
                "Video generation completed",
                job_id=job_id,
                user_id=job.user_id,
                variant_count=len(final_outputs),
                retry_count=job.retry_count
            )
                
    except Exception as e:
        error_msg = str(e).lower()
        
        # Categorize error type
        if "quota" in error_msg or "rate limit" in error_msg:
            error_category = ErrorCategory.SYSTEM_ERROR
            user_message = "Our video service is temporarily busy. Your credits have been refunded. Please try again in a moment."
        elif "api key" in error_msg or "authentication" in error_msg:
            error_category = ErrorCategory.SYSTEM_ERROR
            user_message = "Video generation service authentication failed. Please contact support."
        elif "invalid" in error_msg or "unsupported" in error_msg:
            error_category = ErrorCategory.USER_ERROR
            user_message = "Invalid image format. Please upload a valid image for video generation."
        elif "timeout" in error_msg:
            error_category = ErrorCategory.TIMEOUT_ERROR
            user_message = "Video generation timed out. Your credits have been refunded. Please try again."
        else:
            error_category = ErrorCategory.SYSTEM_ERROR
            user_message = "Video generation failed. Your credits have been refunded. Please try again."
        
        logger.error(
            "Video generation failed",
            job_id=job_id,
            user_id=user_id,  # ✅ Use captured value instead of job.user_id
            error_category=error_category.value,
            exception=e,
            retry_count=initial_retry_count  # ✅ Use captured value instead of job.retry_count
        )
        
        with Session(engine) as db:
            job = db.get(Job, job_id)
            if job:
                # Check if job is still PROCESSING (not already handled)
                if job.status != JobStatus.PROCESSING:
                    print(f"Job {job_id} already marked as {job.status} - skipping error handling")
                    return
                
                # Check if we should retry (not for user errors)
                if error_category != ErrorCategory.USER_ERROR and job.retry_count < job.max_retries:
                    logger.warning(
                        f"Retrying video job due to {error_category.value}",
                        job_id=job_id,
                        user_id=job.user_id,
                        attempt=job.retry_count + 1,
                        max_retries=job.max_retries
                    )
                    job.retry_count += 1
                    job.last_retry_at = datetime.now(timezone.utc)
                    job.status = JobStatus.PENDING
                    db.commit()
                    
                    # Retry with exponential backoff
                    delay = calculate_backoff_delay(job.retry_count)
                    await asyncio.sleep(delay)
                    await generate_veo_reel(job_id, image_bytes)
                    return
                
                # Max retries exceeded or user error
                job.status = JobStatus.FAILED
                job.error_message = user_message
                job.error_category = error_category
                
                # Refund credits based on error category
                try:
                    refund_credits(
                        db, 
                        job.user_id, 
                        job.id, 
                        "video", 
                        error_category=error_category,
                        description=f"Video generation failed: {error_category.value}"
                    )
                    if error_category != ErrorCategory.USER_ERROR:
                        logger.info("Credits refunded", job_id=job_id, user_id=job.user_id)
                except Exception as refund_error:
                    logger.error("Credit refund failed", job_id=job_id, exception=refund_error)
                
                db.commit()
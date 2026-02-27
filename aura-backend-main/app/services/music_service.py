import asyncio
import os
import uuid
from datetime import datetime, timezone, timedelta
from sqlmodel import Session
from app.core.db import engine
from app.models.job import Job, JobStatus, JOB_TIMEOUTS
from app.core.config import settings
from app.core.credits import refund_credits
from app.services.s3_service import upload_to_s3, download_from_s3, extract_s3_key_from_url
import subprocess
import tempfile

async def remove_audio_from_video(video_data: bytes) -> bytes:
    """Strip audio from video using FFmpeg"""
    with tempfile.NamedTemporaryFile(delete=False, suffix='_input.mp4') as input_file:
        input_path = input_file.name
        input_file.write(video_data)
    
    output_path = input_path.replace('_input.mp4', '_silent.mp4')
    
    try:
        # FFmpeg command to copy video without audio
        subprocess.run([
            'ffmpeg',
            '-i', input_path,
            '-c:v', 'copy',  # Copy video stream without re-encoding
            '-an',  # Remove audio stream
            '-y',  # Overwrite output file
            output_path
        ], check=True, capture_output=True)
        
        # Read the silent video
        with open(output_path, 'rb') as f:
            silent_video_data = f.read()
        
        return silent_video_data
    
    finally:
        # Cleanup temp files
        if os.path.exists(input_path):
            os.remove(input_path)
        if os.path.exists(output_path):
            os.remove(output_path)


async def mux_music(video_url: str, job_id: uuid.UUID):
    """
    Mux a video with default background music.

    Args:
        video_url: S3 URL of the video to add music to
        job_id: Job UUID for tracking
    """
    temp_dir = f"/tmp/aura_mux/{job_id}"
    os.makedirs(temp_dir, exist_ok=True)

    local_video = f"{temp_dir}/input_video.mp4"
    local_audio = f"{temp_dir}/input_audio.mp3"
    local_output = f"{temp_dir}/final_reel.mp4"

    # Start the DB session
    with Session(engine) as db:
        job = db.get(Job, job_id)
        if not job:
            return

        # Set timeout tracking
        now = datetime.now(timezone.utc)
        job.status = JobStatus.PROCESSING
        job.started_at = now
        job.timeout_at = now + timedelta(seconds=JOB_TIMEOUTS["mux"])
        db.commit()

        try:
            # 1. Download video from S3
            print(f"Downloading video from S3 for job {job_id}...")
            video_key = extract_s3_key_from_url(video_url)
            video_bytes = await download_from_s3(video_key)

            # 2. Download default audio from S3
            print(f"Downloading default audio from S3...")
            audio_bytes = await download_from_s3(settings.DEFAULT_AUDIO_S3_KEY)

            # 3. Write bytes to local files
            print(f"Writing video and audio files for job {job_id}...")
            with open(local_video, 'wb') as f:
                f.write(video_bytes)
            with open(local_audio, 'wb') as f:
                f.write(audio_bytes)

            # 4. FFmpeg Muxing
            cmd = [
                'ffmpeg', '-y',
                '-i', local_video,
                '-i', local_audio,
                '-c:v', 'copy',
                '-c:a', 'aac',
                '-map', '0:v:0',
                '-map', '1:a:0',
                '-shortest',
                local_output
            ]

            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await process.communicate()

            if process.returncode != 0:
                raise Exception(f"FFmpeg Error: {stderr.decode()}")

            # 5. Upload result to S3
            print(f"Uploading muxed video to S3...")
            with open(local_output, 'rb') as f:
                output_bytes = f.read()

            file_path = f"jobs/{job_id}/final_reel.mp4"
            final_url = await upload_to_s3(output_bytes, file_path, "video/mp4")

            # 6. Update job with structured output
            db.refresh(job)
            if job.status != JobStatus.PROCESSING:
                print(f"Job {job_id} already marked as {job.status} - skipping completion")
                return

            output_data = {
                "url": final_url,
                "type": "video",
                "index": 0,
                "variant": None,
                "duration": None,
                "rank": None
            }
            job.output_urls = [output_data]
            job.status = JobStatus.COMPLETED
            print(f"Music muxing completed successfully for job {job_id}")

        except Exception as e:
            print(f"Music Muxing Error: {e}")
            db.refresh(job)
            if job.status != JobStatus.PROCESSING:
                print(f"Job {job_id} already handled - skipping error handling")
                return
            job.status = JobStatus.FAILED
            job.error_message = "Music muxing failed. Please try again."
            # No refund needed since muxing is free

        finally:
            db.add(job)
            db.commit()

            # Final Cleanup of files
            for f in [local_video, local_audio, local_output]:
                if os.path.exists(f):
                    os.remove(f)
            if os.path.exists(temp_dir):
                try:
                    os.rmdir(temp_dir)
                except:
                    pass
                
                
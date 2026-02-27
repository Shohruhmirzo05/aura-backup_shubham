from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile, Form, File, Query, Header
from sqlmodel import Session, select, func
from app.core.db import get_session
from app.models.job import Job, JobStatus, JobType, CreditState
from app.services.ai_service import generate_nano_variants, generate_veo_reel
import uuid
from app.core.config import settings
from app.services.music_service import mux_music
from app.services.s3_service import upload_to_s3
from app.schemas.response import success_response, error_response, JobStatusResponse, OutputUrl
from app.core.credits import check_sufficient_credits, deduct_credits, get_user_balance, get_transaction_history, CREDIT_COSTS
from app.models.user import User
from app.core.idempotency import IdempotencyService
from app.core.dependencies import rate_limit_dependency
from app.core.rate_limit import RateLimitService
from app.core.auth import get_current_user_id
from typing import Optional

router = APIRouter()


@router.post("/enhance-shot")
async def process_shot(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_session),
    user_id: uuid.UUID = Depends(get_current_user_id),
    rate_limit_check: bool = Depends(rate_limit_dependency),
    style: str = Form(...),
    image: UploadFile = File(...),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key")
):
    # 1. Check for duplicate request
    existing_job = IdempotencyService.check_existing_job(db, idempotency_key, user_id)
    if existing_job:
        return success_response(
            message="Job already exists (duplicate request)",
            data={
                "job_id": existing_job.id,
                "status": existing_job.status.value,
                "credits_remaining": get_user_balance(db, user_id)
            }
        )
    
    # 2. Check if user has sufficient credits
    if not check_sufficient_credits(db, user_id, "photo"):
        raise HTTPException(
            status_code=402,
            detail=f"Insufficient credits. Required: {CREDIT_COSTS['photo']}, Available: {get_user_balance(db, user_id)}"
        )
    
    # 3. Get the bytes right now
    image_bytes = await image.read()

    # 4. Create the job record
    new_job = Job(
        user_id=user_id,
        type=JobType.PHOTO,
        style=style,
        status=JobStatus.PENDING,
        idempotency_key=idempotency_key
    )
    db.add(new_job)
    db.commit()
    db.refresh(new_job)
    
    # 5. Check daily credit spending limit
    RateLimitService.check_daily_credit_limit(db, user_id, CREDIT_COSTS["photo"])
    
    # 6. Deduct credits
    try:
        new_balance = deduct_credits(db, user_id, new_job.id, "photo")
    except ValueError as e:
        raise HTTPException(status_code=402, detail=str(e))
    
    # 7. Record credit spending for daily limit tracking
    RateLimitService.record_credit_spending(db, user_id, CREDIT_COSTS["photo"])

    # 8. Pass the BYTES directly to the task
    background_tasks.add_task(generate_nano_variants, new_job.id, image_bytes)

    return success_response(
        message="Photo enhancement job queued successfully",
        data={
            "job_id": new_job.id, 
            "status": "queued",
            "credits_remaining": new_balance
        }
    )


@router.post("/generate-reel")
async def create_reel(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_session),
    user_id: uuid.UUID = Depends(get_current_user_id),
    rate_limit_check: bool = Depends(rate_limit_dependency),
    image: UploadFile = File(...),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key")
):
    # 1. Check for duplicate request
    existing_job = IdempotencyService.check_existing_job(db, idempotency_key, user_id)
    if existing_job:
        return success_response(
            message="Job already exists (duplicate request)",
            data={
                "job_id": existing_job.id,
                "status": existing_job.status.value,
                "credits_remaining": get_user_balance(db, user_id)
            }
        )
    
    # 2. Check if user has sufficient credits
    if not check_sufficient_credits(db, user_id, "video"):
        raise HTTPException(
            status_code=402,
            detail=f"Insufficient credits. Required: {CREDIT_COSTS['video']}, Available: {get_user_balance(db, user_id)}"
        )
    
    # 3. Capture the image bytes immediately
    image_bytes = await image.read()

    # 4. Initialize the Video Job
    new_job = Job(
        user_id=user_id,
        type=JobType.VIDEO,
        status=JobStatus.PENDING,
        idempotency_key=idempotency_key
    )
    db.add(new_job)
    db.commit()
    db.refresh(new_job)
    
    # 5. Check daily credit spending limit
    RateLimitService.check_daily_credit_limit(db, user_id, CREDIT_COSTS["video"])
    
    # 6. Deduct credits
    try:
        new_balance = deduct_credits(db, user_id, new_job.id, "video")
    except ValueError as e:
        raise HTTPException(status_code=402, detail=str(e))
    
    # 7. Record credit spending for daily limit tracking
    RateLimitService.record_credit_spending(db, user_id, CREDIT_COSTS["video"])

    # 8. Kick off the Veo background task
    background_tasks.add_task(generate_veo_reel, new_job.id, image_bytes)

    return success_response(
        message="Video generation started. Use the status endpoint to poll for the result.",
        data={
            "job_id": new_job.id, 
            "status": "queued",
            "credits_remaining": new_balance
        }
    )


@router.post("/mux-music")
async def create_mux_job(
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_session),
    user_id: uuid.UUID = Depends(get_current_user_id),
    rate_limit_check: bool = Depends(rate_limit_dependency),
    video_url: str = Form(..., description="S3 URL of the video from generate-reel"),
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key")
):
    """
    Mux video with background music.

    - video_url: S3 URL from a previous generate-reel job
    - Uses default background music from S3 (assets/default_music.mp3)
    """
    # Music muxing is free (bundled with video generation)

    # 1. Check for duplicate request
    existing_job = IdempotencyService.check_existing_job(db, idempotency_key, user_id)
    if existing_job:
        return success_response(
            message="Job already exists (duplicate request)",
            data={"job_id": existing_job.id, "status": existing_job.status.value}
        )

    # 2. Validate video_url is from our S3 bucket
    if settings.S3_BUCKET_NAME not in video_url:
        raise HTTPException(
            status_code=400,
            detail="Invalid video URL. Must be from a previous generate-reel job."
        )

    # 3. Create the job
    new_job = Job(
        user_id=user_id,
        type=JobType.MUX,
        status=JobStatus.PENDING,
        input_url=video_url,  # Store the source video URL
        credit_state=CreditState.DEDUCTED,  # Set as deducted since it's free
        idempotency_key=idempotency_key
    )

    db.add(new_job)
    db.commit()
    db.refresh(new_job)

    # 4. Start background task with video URL
    background_tasks.add_task(mux_music, video_url, new_job.id)

    return success_response(
        message="Music muxing job queued successfully",
        data={
            "job_id": new_job.id,
            "status": "queued"
        }
    )


@router.get("/studio")
async def get_studio_history(
    db: Session = Depends(get_session),
    user_id: uuid.UUID = Depends(get_current_user_id),
    type: str = Query("all", description="Filter by type: all, photo, video, mux"),
    limit: int = Query(20, ge=1, le=100, description="Number of items to return"),
    offset: int = Query(0, ge=0, description="Number of items to skip")
):
    """
    Get user's studio history with all completed jobs.
    Returns photos and reels organized by date (newest first).
    """
    # Build query for completed jobs
    statement = select(Job).where(
        Job.user_id == user_id,
        Job.status == JobStatus.COMPLETED
    )
    
    # Apply type filter
    if type != "all":
        if type == "photo":
            statement = statement.where(Job.type == JobType.PHOTO)
        elif type == "video":
            statement = statement.where(Job.type == JobType.VIDEO)
        elif type == "mux":
            statement = statement.where(Job.type == JobType.MUX)
        else:
            raise HTTPException(status_code=400, detail="Invalid type. Must be: all, photo, video, or mux")
    
    # Order by newest first
    statement = statement.order_by(Job.created_at.desc())
    
    # Get total count efficiently
    count_statement = select(func.count(Job.id)).where(
        Job.user_id == user_id,
        Job.status == JobStatus.COMPLETED
    )
    if type != "all":
        if type == "photo":
            count_statement = count_statement.where(Job.type == JobType.PHOTO)
        elif type == "video":
            count_statement = count_statement.where(Job.type == JobType.VIDEO)
        elif type == "mux":
            count_statement = count_statement.where(Job.type == JobType.MUX)
    
    total = db.exec(count_statement).one()
    
    # Apply pagination
    statement = statement.offset(offset).limit(limit)
    jobs = db.exec(statement).all()
    
    # Format response
    jobs_data = []
    for job in jobs:
        # Convert output_urls to OutputUrl objects
        output_urls = []
        if job.output_urls:
            for output in job.output_urls:
                if isinstance(output, dict):
                    output_urls.append(OutputUrl(**output))
                else:
                    # Fallback for old string format
                    output_urls.append(OutputUrl(
                        url=output,
                        type="image" if job.type == JobType.PHOTO else "video",
                        index=len(output_urls)
                    ))
        
        job_data = {
            "job_id": str(job.id),
            "type": job.type.value,
            "style": job.style,
            "created_at": job.created_at.isoformat(),
            "output_urls": [url.model_dump() for url in output_urls]
        }
        jobs_data.append(job_data)
    
    return success_response(
        message="Studio history retrieved successfully",
        data={
            "jobs": jobs_data,
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": (offset + limit) < total
        }
    )


@router.get("/credits")
async def get_credits(
    db: Session = Depends(get_session),
    user_id: uuid.UUID = Depends(get_current_user_id),
    include_history: bool = False,
    limit: int = 50,
    offset: int = 0
):
    """Get user's credit balance and optionally transaction history"""
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    response_data = {
        "balance": user.credits,
        "costs": CREDIT_COSTS
    }
    
    if include_history:
        transactions = get_transaction_history(db, user_id, limit, offset)
        response_data["transactions"] = [
            {
                "id": str(tx.id),
                "amount": tx.amount,
                "type": tx.type.value,
                "balance_after": tx.balance_after,
                "description": tx.description,
                "job_id": str(tx.job_id) if tx.job_id else None,
                "created_at": tx.created_at.isoformat()
            }
            for tx in transactions
        ]
    
    return success_response(
        message="Credit information retrieved successfully",
        data=response_data
    )


@router.get("/status/{job_id}")
async def get_job_status(job_id: uuid.UUID, db: Session = Depends(get_session)):
    job = db.get(Job, job_id)
    if not job: 
        raise HTTPException(status_code=404, detail="Job not found")
    
    # Convert output_urls to OutputUrl objects
    output_urls = []
    if job.status == JobStatus.COMPLETED and job.output_urls:
        for output in job.output_urls:
            if isinstance(output, dict):
                output_urls.append(OutputUrl(**output))
            else:
                # Fallback for old string format
                output_urls.append(OutputUrl(
                    url=output,
                    type="image" if job.type == JobType.PHOTO else "video",
                    index=len(output_urls)
                ))
    
    response_data = JobStatusResponse(
        job_id=str(job.id),
        type=job.type.value,
        status=job.status.value,
        output_urls=output_urls,
        error_message=job.error_message,
        error_category=job.error_category.value if job.error_category else None,
        retry_count=job.retry_count,
        credit_state=job.credit_state.value,
        created_at=job.created_at.isoformat()
    )
    
    return success_response(
        message="Job status retrieved successfully",
        data=response_data.model_dump()
    )
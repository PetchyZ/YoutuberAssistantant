from fastapi import APIRouter, HTTPException, Depends, Query, Path
from pydantic import BaseModel
from app.services.channel_profile_service import ChannelProfileService
from app.services.youtube_service import YouTubeService

class UpdateChannelProfileRequest(BaseModel):
    profile_text: str
    metadata: dict

router = APIRouter()

# Dependency Providers
def get_youtube_service() -> YouTubeService:
    return YouTubeService()

def get_channel_profile_service() -> ChannelProfileService:
    return ChannelProfileService()

def get_subscriber_band(sub_count: int) -> str:
    if sub_count < 10000:
        return "<10K"
    elif sub_count < 50000:
        return "10K-50K"
    elif sub_count < 100000:
        return "50K-100K"
    elif sub_count < 500000:
        return "100K-500K"
    else:
        return "500K+"
   
@router.post("/insert-data/{channel_id}")
async def insert_data(
    channel_id : str = Path(..., description="Youtube channel id that you want to search"),
    channel_amount : int = Query(..., ge=1, le=50),
    video_amount : int = Query(..., ge=1, le=50),
    youtube_service: YouTubeService = Depends(get_youtube_service),
    channel_profile_service: ChannelProfileService = Depends(get_channel_profile_service)
):
    try:
        created_count = 0
        skipped_count = 0
        # 1. ดึงข้อมูลรายละเอียดของช่องเรา
        channel_info = await youtube_service.get_channel_details(channel_id)
        if not channel_info:
            raise HTTPException(status_code=404, detail="Channel not found")

        broad_category = channel_info.get("category", "Gaming")
        print(f"🔍 Searching channels for category: '{broad_category}'...")
        candidate_ids = await youtube_service.search_similar_channels([broad_category], max_results=channel_amount)
        print(f"📌 Found candidate IDs: {candidate_ids}")

        for cand_id in candidate_ids:
            cand_info = await youtube_service.get_channel_details(cand_id)
            if not cand_info:
                continue

            cand_subs = int(cand_info.get("subscriber_count", 0))
            cand_videos = await youtube_service.get_channel_recent_videos(cand_id, max_results=video_amount)
            if not cand_videos:
                continue

            cand_topics = [v.get("title") for v in cand_videos if v.get("title")]
            cand_views = sum(v.get("view_count", 0) for v in cand_videos) // len(cand_videos)

            cand_profile = {
                "channel_id": cand_id,
                "channel_title": cand_info.get("title", "Unknown"),
                "category": cand_info.get("category", "Gaming"),
                "subscriber_band": get_subscriber_band(cand_subs),
                "content_style": "Video Creator",
                "avg_views": cand_views,
                "topics": cand_topics
            }
                    
            profile_text = f"""
                Channel Name: {cand_profile['channel_title']}
                Category: {cand_profile['category']}
                Subscriber Band: {cand_profile['subscriber_band']}
                Content Style: {cand_profile['content_style']}
                Average Views: {cand_profile['avg_views']}
                Key Topics: {', '.join(cand_topics)}
            """

            created = channel_profile_service.create_channel_profile(
                channel_id=cand_id,
                profile_text = profile_text,
                metadata={
                    "channel_title": cand_profile["channel_title"],
                    "category": cand_profile["category"],
                    "subscriber_band": cand_profile["subscriber_band"],
                    "content_style": cand_profile["content_style"],
                    "key_topics": ", ".join(cand_topics),
                    "avg_views": cand_views,
                }
            )

            if created:
                created_count += 1
            else:
                skipped_count += 1

        return {
            "created": created_count,
            "skipped_existing": skipped_count,
}
    except HTTPException as he:
        raise he

@router.put("/{channel_id}")
async def update_channel_profile(
    channel_id: str = Path(..., description = "Youtube channel ID to update"),
    request: UpdateChannelProfileRequest = ...,
    channel_profile_service: ChannelProfileService = Depends(
        get_channel_profile_service
    ),
):
    updated = channel_profile_service.update_channel_profile(
        channel_id = channel_id,
        profile_text = request.profile_text,
        metadata=request.metadata,
    )

    if not updated:
        raise HTTPException(status_code = 404, detail="Channel not found")
    return {"updated": True, "channel_id": channel_id}
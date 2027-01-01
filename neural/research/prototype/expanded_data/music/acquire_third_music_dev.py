"""Restore only the separately frozen third public-domain music development cohort."""
from acquire_second_music_bank import PLANS, main

if __name__ == "__main__":
    PLANS.clear()
    PLANS["historical"] = ("THIRD_MUSIC_DEV_PLAN.json", "05db7205e5d0f3dff91f5dc8fe04747887450005892ac8580909693f7896fce7")
    main()

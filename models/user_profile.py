from typing import List, Optional
import json

class UserTasteProfile:
    def __init__(self, user_id: str):
        self.user_id = user_id
        self.favorite_brands: List[str] = []
        self.interests: List[str] = []
        self.avoids: List[str] = []
        self.preferred_budget: List[int] = [0, 999999]

    def to_dict(self):
        return {
            "user_id": self.user_id,
            "favorite_brands": self.favorite_brands,
            "interests": self.interests,
            "avoids": self.avoids,
            "preferred_budget": self.preferred_budget
        }

    @classmethod
    def from_dict(cls, data: dict):
        profile = cls(data.get("user_id", "anonymous"))
        profile.favorite_brands = data.get("favorite_brands", [])
        profile.interests = data.get("interests", [])
        profile.avoids = data.get("avoids", [])
        profile.preferred_budget = data.get("preferred_budget", [0, 999999])
        return profile

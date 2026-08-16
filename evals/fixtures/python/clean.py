import json


def load_user(user_id: str) -> dict:
    with open("users.json", encoding="utf-8") as f:
        users = json.load(f)
    return users[user_id]


def build_report(users: list[dict]) -> list[dict]:
    return [{"name": u["name"], "score": u["score"]} for u in users]

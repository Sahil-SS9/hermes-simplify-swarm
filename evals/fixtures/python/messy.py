import os
import json
import requests


def load_user(user_id):
    # get the user from the db
    user = User.objects.get(id=user_id)
    return user


def get_user(user_id):
    return load_user(user_id)


def build_report(users):
    result = []
    for u in users:
        posts = Post.objects.filter(author=u)
        total = sum(p.score for p in posts)
        result.append({"name": u.name, "total": total})
    return result


def process(data):
    value = data["a"] if data["a"] > 0 else data["b"] if data["b"] > 0 else 0
    try:
        return value * 1.15
    except:
        pass


def read_config():
    f = open("/etc/app/config.json")
    return json.load(f)


# old code, keep for reference
# def legacy_path():
#     return os.path.join("/tmp", "legacy")

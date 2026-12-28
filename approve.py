"""확인받은 게시물에 발행 시각을 정한다. 이미 잡힌 날은 건너뛰고 다음 빈 날에 넣는다.

  python approve.py <id> [<id> ...]         하루 per_day개씩, 내일부터
  python approve.py --today <id> [...]      오늘 지금부터 (min_gap_hours 간격으로 올라간다)
하루 개수와 시각은 queue.json의 per_day, times에서 바꾼다.
"""
import json, sys
from collections import Counter
from datetime import datetime, timedelta

from publish import KST, ROOT, check


def main(args):
    today = "--today" in args
    ids = [a for a in args if a != "--today"]
    queue = json.loads((ROOT / "queue.json").read_text("utf-8"))
    posts = {p["id"]: p for p in queue["posts"]}
    if not ids or set(ids) - set(posts):
        sys.exit(f"queue.json에 있는 id를 적어 주세요: {sorted(posts)}")
    if len(queue["times"]) < queue["per_day"]:
        sys.exit("times에 per_day만큼 시각을 적어 주세요")
    now = datetime.now(KST)
    taken = Counter(p["publish_at"][:10] for p in posts.values() if p.get("approved") and p["id"] not in ids)
    day = now.date() + timedelta(days=1)
    for i in ids:
        if today:
            at = now.strftime("%Y-%m-%d %H:%M")
        else:
            while taken[day.isoformat()] >= queue["per_day"]:
                day += timedelta(days=1)
            at = f"{day} {queue['times'][taken[day.isoformat()]]}"
            taken[day.isoformat()] += 1
        posts[i].update(publish_at=at, approved=True)
        print(at, posts[i]["title"])
    check(queue["posts"])
    (ROOT / "queue.json").write_text(json.dumps(queue, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])

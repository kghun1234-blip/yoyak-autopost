"""발행 시각이 된 카드나 릴스를 인스타그램 공식 API로 올린다. 표준 라이브러리만 쓴다.

  python publish.py --check     대기열과 파일만 검사 (인터넷 연결 없음)
  python publish.py             발행 시각이 지난 게시물 하나 올리기
  python publish.py --dry-run   연결과 파일 처리까지 확인하고 공개하지 않기
"""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KST = timezone(timedelta(hours=9))
API = os.environ.get("IG_API", "https://graph.facebook.com/v27.0")
UPLOAD = os.environ.get("IG_UPLOAD", "https://rupload.facebook.com/ig-api-upload")
POLL = float(os.environ.get("POLL_SECONDS", "20"))


def load(name):
    return json.loads((ROOT / name).read_text("utf-8"))


def files(post):
    return sorted((ROOT / "media" / post["id"]).glob("*.jpg"))


def reel(post):
    """reel.mp4가 있으면 카드 대신 릴스로 올린다."""
    f = ROOT / "media" / post["id"] / "reel.mp4"
    return f if f.is_file() else None


def caption(post):
    return (ROOT / "media" / post["id"] / "caption.txt").read_text("utf-8").strip()


def when(post):
    return datetime.strptime(post["publish_at"], "%Y-%m-%d %H:%M").replace(tzinfo=KST)


def call(method, path, **params):
    params["access_token"] = os.environ["IG_TOKEN"]
    data = urllib.parse.urlencode(params)
    url = f"{API}/{path}"
    req = (urllib.request.Request(url, data.encode(), method="POST") if method == "POST"
           else urllib.request.Request(f"{url}?{data}"))
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        # 주소에 토큰이 들어 있으므로 응답 본문만 남긴다
        sys.exit(f"인스타그램 오류 {e.code} ({path}): {e.read().decode(errors='replace')}")


def upload(cid, path):
    """릴스 영상 파일을 인스타그램에 직접 보낸다."""
    url = f"{UPLOAD}/{API.rsplit('/', 1)[1]}/{cid}"
    data = path.read_bytes()
    req = urllib.request.Request(url, data, method="POST", headers={
        "Authorization": f"OAuth {os.environ['IG_TOKEN']}", "offset": "0", "file_size": str(len(data)),
        "Content-Type": "application/octet-stream"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            res = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"영상 보내기 오류 {e.code}: {e.read().decode(errors='replace')}")
    if not res.get("success"):
        sys.exit(f"영상을 보내지 못했어요: {res}")


def check(posts):
    bad, seen, heads = [], set(), {}
    for p in posts:
        i = p["id"]
        if i in seen:
            bad.append(f"{i}: id가 겹쳐요")
        seen.add(i)
        if p.get("approved") and not p.get("publish_at"):
            bad.append(f"{i}: 승인했지만 발행 시각이 없어요")
        if p.get("publish_at"):
            try:
                when(p)
            except ValueError:
                bad.append(f"{i}: 발행 시각은 'YYYY-MM-DD HH:MM'으로 적어요")
        if not (ROOT / "media" / i / "caption.txt").is_file():
            bad.append(f"{i}: caption.txt가 없어요")
        elif len(caption(p)) > 2200 or len(re.findall(r"#\w", caption(p))) > 30:
            bad.append(f"{i}: 본문은 2,200자, 해시태그는 30개까지예요")
        else:
            # 앞 40자가 같으면 중복 확인이 서로 다른 게시물을 헷갈린다
            head = "".join(caption(p).split())[:40]
            if head in heads:
                bad.append(f"{i}: 본문 첫머리가 {heads[head]}와 같아요")
            heads[head] = i
        imgs = files(p)
        if not 2 <= len(imgs) <= 10:
            bad.append(f"{i}: 카드는 2~10장이에요 (지금 {len(imgs)}장)")
        v = reel(p)
        if v:
            b = v.read_bytes()
            if b[4:8] != b"ftyp" or not 0 < b.find(b"moov") < b.find(b"mdat") or len(b) > 300 * 1024 * 1024:
                bad.append(f"{i}: reel.mp4는 300MB 이하이고 moov가 앞에 있는 MP4여야 해요")
        bad += [f"{i}: 이미지는 JPEG만 돼요 {f.name}" for f in imgs if f.read_bytes()[:3] != b"\xff\xd8\xff"]
    if bad:
        sys.exit("\n".join(bad))


def wait(cid):
    for _ in range(30):
        s = call("GET", cid, fields="status_code,status")
        if s["status_code"] == "FINISHED":
            return
        if s["status_code"] in ("ERROR", "EXPIRED"):
            sys.exit(f"인스타그램이 파일을 처리하지 못했어요: {s}")
        time.sleep(POLL)
    sys.exit("인스타그램 처리가 끝나지 않았어요")


def prepare(uid, post):
    """카드나 릴스를 인스타그램에 넘기고 처리가 끝날 때까지 기다린다. 아직 공개되지 않는다."""
    if reel(post):
        cid = call("POST", f"{uid}/media", media_type="REELS", upload_type="resumable", caption=caption(post),
                   share_to_feed="true", thumb_offset=str(post.get("thumb_ms", 0)))["id"]
        upload(cid, reel(post))
        wait(cid)
        return cid
    base = f"{os.environ['MEDIA_BASE']}/media/{urllib.parse.quote(post['id'])}/"
    kids = [call("POST", f"{uid}/media", image_url=base + f.name, is_carousel_item="true")["id"]
            for f in files(post)]
    for k in kids:
        wait(k)
    cid = call("POST", f"{uid}/media", caption=caption(post), media_type="CAROUSEL", children=",".join(kids))["id"]
    wait(cid)
    return cid


def main():
    queue = load("queue.json")
    posts, account = queue["posts"], queue["account"]
    check(posts)
    if "--check" in sys.argv:
        print(f"게시물 {len(posts)}개 이상 없음")
        return
    done = load("published.json")
    dry = "--dry-run" in sys.argv
    left = [p for p in posts if p["id"] not in done]
    if dry:
        # 다음에 올릴 것을 우선 시험하고, 예약이 없으면 맨 앞 것을 쓴다. POST_ID로 고를 수도 있다
        pick = os.environ.get("POST_ID")
        ready = sorted((p for p in left if p.get("approved")), key=when)
        post = next((p for p in left if p["id"] == pick), None) if pick else next(iter(ready + left), None)
    else:
        now = datetime.now(KST)
        due = [p for p in left if p.get("approved") and when(p) <= now]
        post = min(due, key=when, default=None)
        last = max((datetime.strptime(d["at"], "%Y-%m-%d %H:%M").replace(tzinfo=KST) for d in done.values()), default=None)
        # 예약이 몇 분 일찍 돌아도 건너뛰지 않게 10분 여유를 둔다
        gap = timedelta(hours=queue.get("min_gap_hours", 0)) - timedelta(minutes=10)
        if post and last and now - last < gap:
            print("앞 게시물과 간격을 두려고 기다려요:", post["title"])
            return
    if not post:
        print("올릴 게시물이 없어요")
        return
    if not account:
        sys.exit("queue.json의 account에 인스타 아이디를 적어 주세요")
    if not os.environ.get("IG_TOKEN"):
        # 계정 연결 전에는 매시간 실패 알림이 가지 않게 조용히 넘어간다
        print("::warning::IG_TOKEN 비밀값이 없어 올리지 않았어요:", post["title"])
        return
    # 토큰 하나에 여러 계정이 연결될 수 있어 아이디로 찾는다
    linked = call("GET", "me/assigned_instagram_accounts", fields="id,username")["data"]
    uid = next((a["id"] for a in linked if a["username"] == account), None)
    if not uid:
        sys.exit(f"토큰에 {account} 계정이 연결되어 있지 않아요")
    print("연결된 계정:", account)
    if dry:
        prepare(uid, post)
        print("릴스" if reel(post) else "카드", "파일 처리 확인, 공개하지 않음:", post["title"])
        return
    # 손으로 올렸거나 기록에 실패한 게시물은 다시 올리지 않는다
    recent = call("GET", f"{uid}/media", fields="id,caption", limit=25)["data"]
    # 휴대폰에서 붙여넣거나 뒷부분을 고쳐도 알아보게, 공백을 빼고 앞 40자만 비교한다
    plain = lambda t: "".join((t or "").split())[:40]
    mid = next((m["id"] for m in recent if plain(m.get("caption")) == plain(caption(post))), None)
    if mid:
        print("이미 올라가 있어 기록만 해요:", post["title"])
    else:
        mid = call("POST", f"{uid}/media_publish", creation_id=prepare(uid, post))["id"]
        print("올렸어요:", post["title"])
    done[post["id"]] = {"media_id": mid, "title": post["title"], "at": datetime.now(KST).strftime("%Y-%m-%d %H:%M")}
    (ROOT / "published.json").write_text(json.dumps(done, ensure_ascii=False, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()

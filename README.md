# 유튜브 요약 카드 자동 업로드

매일 7시부터 22시까지 한 시간마다 `queue.json`을 보고, 발행 시각이 지난 게시물을 하나씩 인스타그램 공식 API로 올린다.

- `queue.json`: `account`는 인스타 아이디, `posts`는 게시물 목록. `approved`가 `true`이고 `publish_at`(한국 시간, `YYYY-MM-DD HH:MM`)이 지난 것만 올라간다
- `media/<id>/`: 카드(JPEG, 이름 순서대로)와 본문 `caption.txt`
- 릴스: `media/<id>/reel.mp4`를 넣으면 카드 대신 릴스로 올린다. 1080x1920 MP4(H.264, moov 앞, 편집 목록 없음), 썸네일 위치는 `queue.json`의 `thumb_ms`
- `published.json`: 올린 기록. 본문 앞 40자가 같은 게시물이 계정에 이미 있으면 다시 올리지 않고 기록만 한다
- 검사: `python3 publish.py --check`
- Actions 비밀값: `IG_TOKEN`
- 저장소가 공개 상태여야 인스타그램이 이미지를 가져갈 수 있다

## 확인받은 게시물 예약하기
KKH님이 한 번에 확인한 게시물을 `python3 approve.py <id> ...`로 예약하면 다음 빈 날부터 하루 `per_day`개씩 `times` 시각에 올라간다. 예약은 매시 17분에 돌아서 실제 게시는 조금 늦다. 오늘 바로 올릴 것은 `--today`를 붙인다. 게시물 사이는 `min_gap_hours`시간 이상 띄운다.

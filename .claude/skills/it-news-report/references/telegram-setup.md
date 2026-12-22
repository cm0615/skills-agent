# 텔레그램 봇 설정 안내

사용자에게 아래 순서를 그대로 안내한다. 토큰은 비밀번호와 같으므로 대화창에 붙여 넣지 말고 `.env` 파일에 직접 저장하도록 권한다.

1. 텔레그램에서 **@BotFather** 검색 → 대화 시작 → `/newbot` 입력
2. 봇 이름과 사용자명(끝이 `bot`, 예: `my_itnews_bot`)을 정하면 **토큰**(`123456789:AA...` 형태)을 준다.
3. 방금 만든 봇을 검색해 대화방을 열고 **`/start`** 를 보낸다. (이걸 안 하면 봇이 먼저 메시지를 보낼 수 없다.)
4. 스킬 폴더에 `.env` 파일을 만든다: `.claude/skills/it-news-telegram/.env`
   ```
   TELEGRAM_BOT_TOKEN=123456789:AA...
   TELEGRAM_CHAT_ID=
   ```
5. chat_id 확인:
   ```bash
   python .claude/skills/it-news-telegram/scripts/send_telegram.py --get-chat-id
   ```
   출력된 `chat_id=` 숫자를 `.env`의 `TELEGRAM_CHAT_ID`에 넣는다.
6. 확인: `python .claude/skills/it-news-telegram/scripts/send_telegram.py --check` → `OK`
7. 테스트: `python .claude/skills/it-news-telegram/scripts/send_telegram.py --text "테스트"`

## 자주 나는 오류
- `Unauthorized` → 토큰이 틀림
- `chat not found` / `bot can't initiate conversation` → 봇에게 `/start`를 보내지 않았거나 chat_id가 틀림
- `--get-chat-id`에서 아무것도 안 나옴 → `/start`를 보낸 뒤 다시 실행 (24시간이 지나면 기록이 사라질 수 있음)

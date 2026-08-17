# Meeting Setup Agent

Jicooの予約リクエスト制を前提にしたMeeting Setup AgentのPhase 1実装です。

## 機能

- MeetingSpecとEvidenceを表示するPreview画面
- Preview表示時はJicoo APIを呼ばない
- Commit時にList Bookingsで重複照合してからCreate Bookingを実行
- `POST /v1/bookings` の `name` にMeetingSpec.titleを渡す
- Create成功時は `REQUESTED` として保存し、返信文は生成しない
- Jicoo Webhookで `CONFIRMED` / `CANCELLED` に更新
- Webhook未達時のポーリング補正
- `CONFIRMED` 到達後のみ固定テンプレートの返信文を生成

## 環境変数

`.env` を作成する場合はGitに含めないでください。

```bash
JICOO_API_KEY=your_api_key
JICOO_EVENT_TYPE_ID=your_event_type_id_or_booking_page_url
JICOO_TEAM=optional_team_slug_or_uid
JICOO_WEBHOOK_SECRET=your_webhook_secret
DEFAULT_COUNTERPARTY_EMAIL=no-reply@example.com
DATA_FILE=data/store.json
```

`JICOO_EVENT_TYPE_ID` は `42u7qtlY` のようなID、または
`https://www.jicoo.com/t/.../e/42u7qtlY` のような予約ページURLを指定できます。
`JICOO_TEAM` は未指定の場合、Organization Team APIから自動取得します。
Jicoo API内部ではゲストメールが必要なため、画面では入力させず
`DEFAULT_COUNTERPARTY_EMAIL` を使います。

## 起動

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/uvicorn app.main:app --reload --port 8000
```

ブラウザで `http://127.0.0.1:8000` を開きます。

## テスト

```bash
.venv/bin/pytest
```

# 텔레그램 채널 내보내기 → Claude Code 분석용 변환

## 1. 내보내기 (PC의 Telegram Desktop)

1. 채널 → 오른쪽 위 ⋮ → **Export chat history**
2. ✅ Photos (동영상이나 파일이 있으면 그것도 체크), 크기 제한은 최대로
3. **Format: Machine-readable JSON** ← HTML로 하면 안 됩니다
4. 결과 폴더(`ChatExport_YYYY-MM-DD`)에 `result.json`과 `photos/`가 생기는지 확인

## 2. 변환

```bash
python convert.py "C:\Users\나\Downloads\Telegram Desktop\ChatExport_2026-12-16" candle_data
```

결과물:

- `candle_data/INDEX.md`: 기간, 게시물 수, 월별 목록
- `candle_data/posts/YYYY-MM.md`: 월별 게시물. 본문과 차트 이미지가 함께 들어 있음
- `candle_data/posts.jsonl`: 스크립트 처리용 데이터
- `candle_data/media/`: 게시물에 쓰인 이미지

글 없이 사진만 있는 메시지가 90초 안에 이어 올라오면(앨범) 앞 게시물에 합칩니다. `--merge-seconds 0`을 주면 합치지 않습니다.

## 3. 주의

- 이 저장소는 **공개(public)** 저장소입니다. 변환된 채널 내용(`candle_data/`, `ChatExport_*`)은 여기에 커밋하지 마세요. `.gitignore`로 막아 두었습니다.
- 매매법을 만드는 세션의 저장소가 **비공개(private)** 일 때만 그쪽에 넣어서 쓰세요.

# web (프론트엔드)

```bash
cd web
npm create vite@latest . -- --template react
npm install
npm run dev   # http://localhost:5173
```

`web/.env.local` (커밋하지 않음)

```
# 서버 API 주소. 끝에 /v1까지 넣는다(코드가 뒤에 /places/nearby를 붙인다)
VITE_API_BASE_URL=http://freeseat.duckdns.org/v1
VITE_KAKAO_JS_KEY=카카오_자바스크립트_키
```

서버 API는 `http://freeseat.duckdns.org/v1`(HTTPS는 12/10~13에 붙는다). 내 컴퓨터에서 API를 띄웠다면 `http://localhost:8000/v1`.
겨울(11~3월) 기본 호출은 `prefs=indoor&walk_min=15`, '야외 포함'을 켜면 `prefs` 없이 부른다.

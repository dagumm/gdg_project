# web (프론트엔드)

```bash
cd web
npm create vite@latest . -- --template react
npm install
npm run dev   # http://localhost:5173
```

`web/.env.local` (커밋하지 않음)

```
VITE_API_BASE=http://localhost:8000
VITE_KAKAO_JS_KEY=카카오_자바스크립트_키
```

API가 아직 없으면 `../mock/` 폴더의 JSON을 그대로 불러와 화면을 만든다.

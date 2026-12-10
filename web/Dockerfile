# 웹앱(프론트엔드) 배포 이미지: Vite로 빌드한 정적 파일을 Apache httpd로 내보낸다.
# 화면과 API가 같은 주소(freeseat.duckdns.org)라서 API 주소는 상대 경로 /v1로 넣는다.
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG VITE_API_BASE_URL=/v1
# 카카오 JavaScript 키는 원래 브라우저에 공개되는 키다(카카오 콘솔에 등록한 도메인에서만 동작)
ARG VITE_KAKAO_JS_KEY
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL VITE_KAKAO_JS_KEY=$VITE_KAKAO_JS_KEY
RUN npm run build

FROM httpd:2.4-alpine
COPY --from=build /app/dist/ /usr/local/apache2/htdocs/
EXPOSE 80

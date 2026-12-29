FROM node:24-slim AS build

WORKDIR /app
COPY package.json .
COPY package-lock.json .
RUN npm ci

COPY . .

ARG VITE_API_URL=http://127.0.0.1:8000
ENV VITE_API_URL=$VITE_API_URL

RUN npm run build
FROM nginxinc/nginx-unprivileged:alpine
COPY --from=build /app/dist /usr/share/nginx/html
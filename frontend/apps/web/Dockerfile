# Frontend Dockerfile for Glean Web App

# Build stage
FROM node:24-alpine AS builder

WORKDIR /app

# Install pnpm
RUN npm install -g pnpm@10.29.3

# Copy workspace configuration
COPY pnpm-workspace.yaml package.json pnpm-lock.yaml ./
COPY packages/ packages/
COPY apps/web/ apps/web/
COPY turbo.json ./

# Web 容器只构建浏览器端静态资源，无需下载 Electron 二进制
ENV ELECTRON_SKIP_BINARY_DOWNLOAD=1

# Install dependencies
RUN pnpm install --frozen-lockfile

# Build the web app (vite web build, not electron)
RUN pnpm --filter=@glean/web build

# Production stage
FROM nginx:alpine

# Copy built files
COPY --from=builder /app/apps/web/dist /usr/share/nginx/html

# Copy nginx configuration
COPY apps/web/nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]

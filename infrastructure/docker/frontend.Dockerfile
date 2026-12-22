FROM node:22-alpine AS builder
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production

RUN addgroup -g 10001 -S smartattend && adduser -S smartattend -u 10001 -G smartattend

COPY --from=builder --chown=smartattend:smartattend /app/.next ./.next
COPY --from=builder --chown=smartattend:smartattend /app/node_modules ./node_modules
COPY --from=builder --chown=smartattend:smartattend /app/package.json ./package.json

USER smartattend
EXPOSE 3000
CMD ["npm", "run", "start"]

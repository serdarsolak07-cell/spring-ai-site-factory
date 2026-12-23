FROM node:22-alpine
WORKDIR /app
COPY package*.json ./
RUN npm install --omit=dev --no-audit --no-fund
COPY server.js ./
RUN mkdir -p /data && chown -R node:node /data
USER node
EXPOSE 7071
CMD ["node","server.js"]

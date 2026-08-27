FROM node:20-bullseye-slim

# Install Chromium and required fonts/libraries
RUN apt-get update && apt-get install -y \
    chromium \
    fonts-ipafont-gothic fonts-wqy-zenhei fonts-thai-tlwg fonts-kacst fonts-freefont-ttf libxss1 \
    --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

ENV PUPPETEER_SKIP_CHROMIUM_DOWNLOAD=true
ENV PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium
ENV PORT=3000
ENV HOST=0.0.0.0

WORKDIR /app

# pnpm-workspace.yaml carries the build-script approvals and must be present before
# install, otherwise pnpm aborts on puppeteer's unapproved postinstall script.
COPY package.json pnpm-lock.yaml* pnpm-workspace.yaml* ./
RUN npm install -g pnpm && pnpm install --prod

COPY . .

# Session data volume
VOLUME ["/app/.wwebjs_auth"]

EXPOSE 3000

# Cleanup stale locks from previous container runs and start
CMD ["sh", "-c", "find /app/.wwebjs_auth -name 'Singleton*' -delete 2>/dev/null || true; exec node server.js"]

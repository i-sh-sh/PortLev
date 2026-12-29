FROM mcr.microsoft.com/playwright:v1.52.0-noble

WORKDIR /e2e

COPY package.json ./
RUN npm install --no-audit --no-fund

COPY . .

CMD ["node", "run_all_tests.mjs"]

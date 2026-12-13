FROM node:20-slim AS base
WORKDIR /app

COPY package.json ./
RUN npm install

COPY . .

# NEXT_PUBLIC_* variables are inlined into the client JS bundle at build
# time, not read at container start -- so it has to arrive as a build ARG
# and be exported into the build's environment here. Passing it only as a
# runtime `environment:` (e.g. in docker-compose/render.yaml) has no effect
# on a build that already happened.
ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL

RUN npm run build

EXPOSE 3000

# Render (and most PaaS targets) assign the port at runtime via $PORT.
CMD ["sh", "-c", "npm start -- -p ${PORT:-3000}"]

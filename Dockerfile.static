# Static hologram card for https://me.alaahady.com, served by nginx behind Coolify's Caddy proxy
# (Caddy terminates HTTPS and gets the certificate; this container only speaks plain HTTP on port 80).
FROM python:3.12-alpine AS build
WORKDIR /src
COPY . .
RUN python build.py

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD wget -qO- http://127.0.0.1/healthz || exit 1

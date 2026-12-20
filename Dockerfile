FROM nginx:alpine

RUN apk add --no-cache python3

COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY site/ /usr/share/nginx/html/
COPY bills/ /opt/nojutsu/bills/

ENV PYTHONPATH=/opt/nojutsu
ENV PYTHONUNBUFFERED=1

RUN chown -R nginx:nginx /usr/share/nginx/html /var/cache/nginx /var/run \
  && chmod -R a+rX /usr/share/nginx/html /opt/nojutsu

USER root
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1
CMD ["nginx", "-g", "daemon off;"]

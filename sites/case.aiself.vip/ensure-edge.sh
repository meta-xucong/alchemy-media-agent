#!/bin/sh
# Reinstall only a missing case vhost after an edge container replacement.
set -eu
edge=deploy_edge_1
site=/etc/case-aiself/nginx.conf
base=/opt/alchemy-video/infrastructure/deploy/certbot
mount_source() {
    docker inspect --format "{{range .Mounts}}{{if eq .Destination \"$1\"}}{{.Source}}:{{.RW}}{{end}}{{end}}" "$edge"
}
test "$(mount_source /etc/letsencrypt)" = "$base/conf:false"
test "$(mount_source /var/www/certbot)" = "$base/www:false"
main=$(docker exec "$edge" cat /etc/nginx/nginx.conf)
case "$main" in
    *'include /etc/nginx/alchemy-edge-http/*.conf;'*'pass 127.0.0.1:14443;'*)
        dir=/etc/nginx/alchemy-edge-http ;;
    *'/etc/nginx/conf.d/*.conf;'*)
        # The original Compose layout terminates TLS directly on 443.
        dir=/etc/nginx/conf.d
        docker exec "$edge" grep -q 'listen 443 ssl' "$dir/video.conf" ;;
    *)
        echo 'Unrecognized Nginx edge configuration' >&2
        exit 1 ;;
esac
dest="$dir/zz-case.aiself.vip.conf"
if docker exec "$edge" test -f "$dest"; then
    exit 0
fi
docker exec "$edge" test -r /var/www/certbot/sites/case.aiself.vip/current/index.html
docker exec "$edge" test -r /etc/letsencrypt/live/case.aiself.vip/fullchain.pem
docker exec "$edge" nginx -t
tmp=$(mktemp /run/case-aiself.XXXXXXXX)
trap 'rm -f -- "$tmp"' EXIT
if [ "$dir" = /etc/nginx/conf.d ]; then
    sed 's/listen 127\.0\.0\.1:14443 ssl;/listen 443 ssl;\n    listen [::]:443 ssl;/' "$site"
else
    cat "$site"
fi > "$tmp"
grep -q 'ssl_certificate_key /etc/letsencrypt/live/case.aiself.vip/' "$tmp"
chmod 0644 "$tmp"
docker cp "$tmp" "$edge:$dest.next"
docker exec "$edge" mv "$dest.next" "$dest"
if ! docker exec "$edge" nginx -t; then
    docker exec "$edge" rm -f "$dest"
    exit 1
fi
docker exec "$edge" nginx -s reload

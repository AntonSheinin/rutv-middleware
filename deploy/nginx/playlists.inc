location ~ ^/[^/]+\.m3u8$ {
    limit_except GET { deny all; }
    proxy_hide_header Cache-Control;
    add_header Cache-Control "private, no-store" always;
    # Forward the same normalized path that matched the allowlist.
    rewrite ^(/[^/]+\.m3u8)$ $1 break;
    proxy_pass http://rutv_middleware_app;
}

location ^~ /media/logos/ {
    limit_except GET { deny all; }
    proxy_pass http://rutv_middleware_app/media/logos/;
}

location / {
    return 404;
}

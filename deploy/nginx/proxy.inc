proxy_set_header Host $host;
proxy_set_header X-Forwarded-For $remote_addr;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_cache off;
proxy_store off;

# Status-only logs avoid storing playlist filenames and request credentials.
access_log /var/log/nginx/rutv-status.log rutv_status;
error_log /dev/null crit;

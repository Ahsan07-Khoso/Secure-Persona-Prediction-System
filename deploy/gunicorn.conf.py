# Gunicorn settings (used by deploy/secure-persona.service).
bind = "127.0.0.1:8000"   # only Nginx can reach the app
workers = 3               # rule of thumb: 2 x CPU cores + 1
timeout = 120
accesslog = "-"
errorlog = "-"

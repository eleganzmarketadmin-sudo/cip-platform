FROM python:3.12-slim
WORKDIR /srv
COPY index.html ./index.html
EXPOSE 8000
# $PORT est fourni par Railway/Render ; 8000 par défaut en local.
CMD sh -c "python3 -m http.server ${PORT:-8000} --bind 0.0.0.0"

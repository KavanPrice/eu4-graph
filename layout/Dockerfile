FROM python:3.12-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends graphviz \
 && rm -rf /var/lib/apt/lists/*
COPY server.py /srv/server.py
EXPOSE 7880
CMD ["python", "/srv/server.py", "0.0.0.0:7880"]

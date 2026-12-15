FROM python:3.12-slim
RUN pip install --no-cache-dir pillow numpy
WORKDIR /app
COPY eu4graph ./eu4graph
COPY tests ./tests
ENTRYPOINT ["python", "-m", "eu4graph"]
CMD ["--game", "/game", "--out", "/data"]

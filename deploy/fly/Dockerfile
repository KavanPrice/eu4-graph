# The public site in one image: the explorer page, a read-only SPARQL endpoint, and the layout service.
# nginx serves the page, passes /sparql/ to Oxigraph (which holds the whole dataset), and /layout to a
# small Python service that lays graphs out with Graphviz, so browsers only draw.
# The database is built into the image, so the machine needs no volume and a deploy
# replaces the data. Build from the repository root after a build has written
# output/eu4.nq.gz and output/search.json:
#   fly deploy --config deploy/fly/fly.toml --dockerfile deploy/fly/Dockerfile
FROM ghcr.io/oxigraph/oxigraph:0.5.14 AS oxigraph

FROM oxigraph AS load
COPY output/eu4.nq.gz /eu4.nq.gz
RUN ["/usr/local/bin/oxigraph", "load", "--location", "/store", "--file", "/eu4.nq.gz"]
RUN ["/usr/local/bin/oxigraph", "optimize", "--location", "/store"]

# Oxigraph's image is distroless (no shell, no nginx); its binary is built on Debian 12
# with rustls, so it runs on debian:12-slim as it is
FROM debian:12-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends nginx python3 graphviz \
 && rm -rf /var/lib/apt/lists/* /etc/nginx/sites-enabled/default
COPY --from=oxigraph /usr/local/bin/oxigraph /usr/local/bin/oxigraph
COPY --from=load /store /store
COPY deploy/fly/nginx.conf /etc/nginx/conf.d/eu4graph.conf
COPY deploy/fly/start.sh /start.sh
COPY layout/server.py /srv/layout/server.py
COPY web/ /srv/site/
COPY output/search.json /srv/site/data/search.json
EXPOSE 8080
CMD ["/bin/bash", "/start.sh"]

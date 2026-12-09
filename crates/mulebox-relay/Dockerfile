# The relay as an image (docs/phases.md, M27.13; docs/relay.md, In Docker): the static musl
# binary of a release and nothing else. No base image, so no shell, no package manager and no
# other program; its own user (65532), never root. Built by binaries.yml from the binaries it has
# just built and attested, never compiled here. The build context holds:
#   linux/amd64/mulebox-relay, linux/arm64/mulebox-relay   the release's binaries
#   state/                                                  an empty folder
# `mulebox relay install --docker` runs it read-only, with no capabilities and no new
# privileges, its homes in one named volume at /var/lib/mulebox-relay (mode 700 here, copied
# into a new volume by Docker), its settings mounted read-only at /etc/mulebox-relay/relay.json.
FROM scratch
ARG TARGETPLATFORM
COPY --chmod=0755 ${TARGETPLATFORM}/mulebox-relay /mulebox-relay
COPY --chmod=0755 state/ /var/lib/
COPY --chown=65532:65532 --chmod=0700 state/ /var/lib/mulebox-relay/
USER 65532:65532
LABEL org.opencontainers.image.source="https://github.com/typerhack/mulebox" \
      org.opencontainers.image.description="mulebox's relay for remote access" \
      org.opencontainers.image.licenses="MIT"
ENTRYPOINT ["/mulebox-relay"]
CMD ["serve"]

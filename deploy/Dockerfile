FROM scratch
WORKDIR /app
COPY dogear /app/dogear
COPY dist/ /app/web/
ENTRYPOINT ["/app/dogear", "--origin", "https://hirsel-dogear.fly.dev"]

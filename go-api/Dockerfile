FROM golang:1.25-alpine AS build
WORKDIR /src
COPY go.mod main.go ./
RUN go mod tidy && CGO_ENABLED=0 go build -o /out/api .

FROM alpine:3.20
COPY --from=build /out/api /api
EXPOSE 3000
CMD ["/api"]

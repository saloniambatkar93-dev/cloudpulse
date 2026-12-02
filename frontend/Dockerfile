FROM node:20-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
# nginx's entrypoint substitutes ${API_KEY} in this template at container start,
# so the key is injected server-side and never shipped to the browser.
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
EXPOSE 80

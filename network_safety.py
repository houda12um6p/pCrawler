from urllib.parse import urljoin, urlparse


PERMITTED_SCHEME = "http"
PERMITTED_HOST = "127.0.0.1"
PERMITTED_PORT = 8000


def parsed_origin(url):
    parsed_url = urlparse(url)

    try:
        port = parsed_url.port
    except ValueError:
        return None

    if parsed_url.username or parsed_url.password or not parsed_url.hostname:
        return None

    return parsed_url.scheme.lower(), parsed_url.hostname.lower(), port


def permitted_request(url):
    return parsed_origin(url) == (PERMITTED_SCHEME, PERMITTED_HOST, PERMITTED_PORT)


def blocked_request(request, reason):
    return blocked_url(request.url, request.method, request.resource_type, reason)


def blocked_url(url, method, resource_type, reason):
    parsed_url = urlparse(url)

    try:
        port = parsed_url.port
    except ValueError:
        port = None

    return {
        "reason": reason,
        "method": method,
        "scheme": parsed_url.scheme.lower(),
        "host": parsed_url.hostname or "",
        "port": port,
        "path": parsed_url.path or "/",
        "resource_type": resource_type
    }


def install_network_restriction(context, blocked_requests):
    primary_page = {"page": None}

    def route_request(route, request):
        if request.method not in {"GET", "HEAD"}:
            blocked_requests.append(blocked_request(request, "method_not_allowed"))
            route.abort()
        elif not permitted_request(request.url):
            blocked_requests.append(blocked_request(request, "origin_not_allowed"))
            route.abort()
        else:
            response = route.fetch(max_redirects=0)
            location = response.headers.get("location")

            if 300 <= response.status < 400:
                destination = urljoin(request.url, location) if location else request.url
                blocked_requests.append(blocked_url(
                    destination,
                    request.method,
                    request.resource_type,
                    "redirect_not_allowed"
                ))
                route.abort()
            else:
                route.fulfill(response=response)

    def handle_page(page):
        if primary_page["page"] is None:
            primary_page["page"] = page
        else:
            blocked_requests.append({
                "reason": "popup_blocked",
                "method": "",
                "scheme": "",
                "host": "",
                "port": None,
                "path": "",
                "resource_type": "document"
            })
            page.close()

    context.route("**/*", route_request)
    context.on("page", handle_page)

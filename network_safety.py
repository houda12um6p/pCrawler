from urllib.parse import urljoin, urlparse


DEFAULT_ORIGIN = "http://127.0.0.1:8000"


def parsed_origin(url, origin_only=False):
    parsed_url = urlparse(url)

    try:
        port = parsed_url.port
    except ValueError:
        return None

    if (
        parsed_url.scheme.lower() not in {"http", "https"}
        or parsed_url.username
        or parsed_url.password
        or not parsed_url.hostname
    ):
        return None

    if origin_only and (
        parsed_url.path not in {"", "/"}
        or parsed_url.params
        or parsed_url.query
        or parsed_url.fragment
    ):
        return None

    effective_port = port or (443 if parsed_url.scheme.lower() == "https" else 80)
    return parsed_url.scheme.lower(), parsed_url.hostname.lower(), effective_port


def origin_text(origin):
    scheme, host, port = origin

    if (scheme, port) in {("http", 80), ("https", 443)}:
        return f"{scheme}://{host}"

    return f"{scheme}://{host}:{port}"


def configured_origin(target_url, authorized_origin, authorization_confirmed):
    target = parsed_origin(target_url)
    default = parsed_origin(DEFAULT_ORIGIN)

    if target is None:
        raise ValueError("Target URL must use a complete HTTP or HTTPS origin without credentials")

    if authorized_origin is None:
        if target != default:
            raise ValueError("Non-default targets require --authorized-origin and --confirm-authorization")
        return origin_text(default)

    authorized = parsed_origin(authorized_origin, origin_only=True)
    if authorized is None:
        raise ValueError("Authorized origin must contain only an HTTP or HTTPS scheme, host and optional port")
    if "*" in authorized[1]:
        raise ValueError("Authorized origin must not contain wildcards")
    if target != authorized:
        raise ValueError("Target URL origin must exactly match --authorized-origin")
    if authorized != default and not authorization_confirmed:
        raise ValueError("Non-default origins require --confirm-authorization")
    if authorized[1] != "127.0.0.1" and authorized[0] != "https":
        raise ValueError("External authorized origins must use HTTPS")

    return origin_text(authorized)


def permitted_request(url, authorized_origin=DEFAULT_ORIGIN):
    return parsed_origin(url) == parsed_origin(authorized_origin, origin_only=True)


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


def install_network_restriction(context, blocked_requests, authorized_origin=DEFAULT_ORIGIN):
    primary_page = {"page": None}

    def route_request(route, request):
        if request.method not in {"GET", "HEAD"}:
            blocked_requests.append(blocked_request(request, "method_not_allowed"))
            route.abort()
        elif not permitted_request(request.url, authorized_origin):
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

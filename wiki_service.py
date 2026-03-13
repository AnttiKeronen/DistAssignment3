import requests
from xmlrpc.server import SimpleXMLRPCServer
from socketserver import ThreadingMixIn

#Wiki API endpoint
WIKI_OPENSEARCH = "https://en.wikipedia.org/w/api.php"
#headers sent with the request
DEFAULT_HEADERS = {
    "User-Agent": "DistributedSystemsAssignment/1.0"
}

class ThreadedXMLRPCServer(ThreadingMixIn, SimpleXMLRPCServer):
    #multiple client requests at the same time
    daemon_threads = True
class WikiService:

    def ping(self) -> str:
        #test
        return "wiki:pong"

    def opensearch(self, term: str, limit: int = 5):
        #wiki serach
        term = (term or "").strip()
        if not term:
            return {"ok": False, "error": "Cannot be empty."}
        #limit is a valid number
        try:
            limit_i = int(limit)
        except ValueError:
            limit_i = 5
        #Restrict limit
        limit_i = max(1, min(limit_i, 10))
        try:
            #request to Wikipedia API
            r = requests.get(
                WIKI_OPENSEARCH,
                params={
                    "action": "opensearch",
                    "search": term,
                    "limit": limit_i,
                    "namespace": 0,
                    "format": "json",
                    "redirects": "resolve",
                },
                headers=DEFAULT_HEADERS,
                timeout=10,
            )
            #if HTTP request failed
            r.raise_for_status()
            data = r.json()
            #opensearch returns results as
            titles = data[1] if len(data) > 1 else []
            descs = data[2] if len(data) > 2 else []
            urls = data[3] if len(data) > 3 else []
            results = []
            #combine results into dictionaries
            for i in range(min(len(titles), len(urls))):
                results.append(
                    {
                        "title": titles[i],
                        "url": urls[i],
                        "description": descs[i] if i < len(descs) else "",
                    }
                )
            return {"ok": True, "term": term, "results": results}
        except requests.HTTPError as e:
            #403 or 404
            status = getattr(e.response, "status_code", "unknown")
            return {"ok": False, "error": f"Wikipedia HTTP error {status}: {e}"}
        except requests.RequestException as e:
            #network problems
            return {"ok": False, "error": f"Wikipedia request failed: {type(e).__name__}: {e}"}
        except ValueError:
            #invalid JSON responses
            return {"ok": False, "error": "Wikipedia returned invalid JSON."}

def main():
    #Starts
    host = "0.0.0.0"
    port = 9000
    server = ThreadedXMLRPCServer((host, port), allow_none=True, logRequests=True)
    #Registers functions that clients can call
    server.register_introspection_functions()
    server.register_instance(WikiService())
    print(f"Wiki running at http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nWiki shut down...")
if __name__ == "__main__":
    main()
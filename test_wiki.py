from xmlrpc.client import ServerProxy
wiki = ServerProxy("http://127.0.0.1:9000", allow_none=True)
print(wiki.ping())
print(wiki.opensearch("Lappeenranta", 3))
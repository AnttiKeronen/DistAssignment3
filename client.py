import sys
from datetime import datetime
from xmlrpc.client import ServerProxy, Fault, ProtocolError

def Mytimestamp() -> str:
    #Current time
    return datetime.now().strftime("%m/%d/%y - %H:%M:%S")

def iferrors(fn, *args):
    #Remote calls, no crashing
    try:
        return fn(*args)
    except (OSError, ProtocolError) as e:
        return {"ok": False, "error": f"Network/Protocol error: {type(e).__name__}: {e}"}
    except Fault as e:
        return {"ok": False, "error": f"Server fault: {e.faultString}"}

def printtopics(data):
    #print notes
    print(f"\n=== Topic: {data['topic']} ===")
    notes = data.get("notes", [])
    if not notes:
        print("(No notes)")
        return
    for i, n in enumerate(notes, 1):
        print(f"\n[{i}] {n.get('name','')}")
        print(f"Timestamp: {n.get('timestamp','')}")
        print(n.get("text", ""))

def menu():
    #commands
    print("\n--- Notebook Client ---")
    print("1) List topics")
    print("2) Add note")
    print("3) Get topic notes")
    print("4) Wikipedia search")
    print("5) Append Wikipedia top result to topic")
    print("6) Ping server")
    print("0) Exit")

def main():
    #XML-RPC notebook server
    url = "http://127.0.0.1:8000"
    if len(sys.argv) > 1:
        url = sys.argv[1]

    server = ServerProxy(url, allow_none=True)

    #main loop
    while True:
        menu()
        choice = input("Choose: ").strip()

        if choice == "0":
            print("Bye!")
            return

        if choice == "6":
            res = iferrors(server.ping)
            print(res)
            continue

        if choice == "1":
            res = iferrors(server.listalltopics)
            if res.get("ok"):
                print("\nTopics:")
                for t in res.get("topics", []):
                    print(f"- {t}")
            else:
                print("Error:", res.get("error"))
            continue

        if choice == "2":
            topic = input("Topic: ").strip()
            text = input("Text: ").strip()
            ts = input(f"Timestamp (blank = now {Mytimestamp()}): ").strip()

            res = iferrors(server.ADDnote, topic, text, ts, True)
            if res.get("ok"):
                print(f"Saved on {res.get('server')}: {res.get('note_name')} @ {res.get('timestamp')}")
                rep = res.get("replication", [])
                if rep:
                    print("\nReplication report:")
                    for r in rep:
                        print(f"- {r['peer']}: ok={r['ok']} {('err='+r['error']) if r.get('error') else ''}")
            else:
                print("Error:", res.get("error"))
            continue

        if choice == "3":
            topic = input("Topic to fetch: ").strip()
            res = iferrors(server.GETtopic, topic)
            if res.get("ok"):
                printtopics(res["data"])
            else:
                print("Error:", res.get("error"))
            continue

        if choice == "4":
            term = input("Wikipedia search term: ").strip()
            limit = input("How many results? (default 5): ").strip() or "5"
            try:
                limit_i = int(limit)
            except ValueError:
                limit_i = 5
            res = iferrors(server.wikipediasearch, term, limit_i)
            if res.get("ok"):
                results = res.get("results", [])
                if not results:
                    print("No results.")
                else:
                    print("\nResults:")
                    for i, r in enumerate(results, 1):
                        print(f"\n[{i}] {r.get('title','')}")
                        print("URL:", r.get("url", ""))
                        if r.get("description"):
                            print("Desc:", r.get("description"))
            else:
                print("Error:", res.get("error"))
            continue

        if choice == "5":
            #Searches Wikipedia through the server
            topic = input("Topic to append into: ").strip()
            term = input("Wikipedia search term: ").strip()

            res = iferrors(server.appendwikitotopic, topic, term)
            if res.get("ok"):
                print(f"Appended Wikipedia note on {res.get('server')}: {res.get('note_name')}")
                rep = res.get("replication", [])
                if rep:
                    print("\nReplication report:")
                    for r in rep:
                        print(f"- {r['peer']}: ok={r['ok']} {('err='+r['error']) if r.get('error') else ''}")
            else:
                print("Error:", res.get("error"))
            continue
        print("Unknown option.")
if __name__ == "__main__":
    main()
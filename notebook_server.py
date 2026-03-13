import os
import sys
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ET
from xmlrpc.server import SimpleXMLRPCServer
from socketserver import ThreadingMixIn
from xmlrpc.client import ServerProxy, Fault, ProtocolError



#only one thread writes to the xml file at a time
DB_LOCK = threading.Lock()

def Makesafe(s: str) -> str:
    return (s or "").strip()

def Timenow() -> str:
    #timestamp for saved notes
    return datetime.now().strftime("%m/%d/%y - %H:%M:%S")

def loadorinittree(db_file: str) -> ET.ElementTree:
    #If XML does not exist yet, create a new one
    if not os.path.exists(db_file):
        root = ET.Element("data")
        tree = ET.ElementTree(root)
        tree.write(db_file, encoding="utf-8", xml_declaration=True)
        return tree
    try:
        return ET.parse(db_file)
    except ET.ParseError:
        #rename the broken file and create a fresh database
        bad_name = f"{db_file}.corrupt.{int(datetime.now().timestamp())}"
        try:
            os.rename(db_file, bad_name)
        except OSError:
            pass
        root = ET.Element("data")
        tree = ET.ElementTree(root)
        tree.write(db_file, encoding="utf-8", xml_declaration=True)
        return tree

def savecurrenttree(tree: ET.ElementTree, db_file: str) -> None:
    #saves current xml tree to file
    tree.write(db_file, encoding="utf-8", xml_declaration=True)



def Findtopic(root: ET.Element, topic_name: str) -> Optional[ET.Element]:
    #searches an existing topic
    for t in root.findall("topic"):
        if t.get("name") == topic_name:
            return t
    return None

def topictodict(topic_el: ET.Element) -> Dict[str, Any]:
    #converts XML topic data into a dictionary
    topic_name = topic_el.get("name", "")
    notes: List[Dict[str, str]] = []
    for note_el in topic_el.findall("note"):
        note_name = note_el.get("name", "")
        text_el = note_el.find("text")
        ts_el = note_el.find("timestamp")
        notes.append({
            "name": note_name,
            "text": (text_el.text or "").strip() if text_el is not None else "",
            "timestamp": (ts_el.text or "").strip() if ts_el is not None else "",
        })
    return {"topic": topic_name, "notes": notes}


def RPCcall(url: str, method: str, *args):
    #helps server-to-server RPC calls
    try:
        proxy = ServerProxy(url, allow_none=True)
        fn = getattr(proxy, method)
        return fn(*args)
    except (OSError, ProtocolError) as e:
        return {"ok": False, "error": f"RPC network/protocol error: {type(e).__name__}: {e}"}
    except Fault as e:
        return {"ok": False, "error": f"RPC fault: {e.faultString}"}
class ThreadedXMLRPCServer(ThreadingMixIn, SimpleXMLRPCServer):
    # Enables multiple clients
    pass


class NotebookServer:
    def __init__(self, db_file: str, wiki_rpc_url: str, peer_urls: List[str], self_url: str):
        self.db_file = db_file
        self.wiki_rpc_url = wiki_rpc_url
        self.peer_urls = peer_urls
        self.self_url = self_url

    def ping(self) -> Dict[str, Any]:
        #simple test
        return {"ok": True, "server": self.self_url, "time": Timenow()}

    def listalltopics(self) -> Dict[str, Any]:
        #Returns all topic names
        with DB_LOCK:
            tree = loadorinittree(self.db_file)
            root = tree.getroot()
            topics = [t.get("name", "") for t in root.findall("topic")]
        topics = sorted([t for t in topics if t], key=str.lower)
        return {"ok": True, "topics": topics}

    def GETtopic(self, topic: str) -> Dict[str, Any]:
        #Returns all notes to one topic
        topic = Makesafe(topic)
        if not topic:
            return {"ok": False, "error": "Topic cannot be empty."}
        with DB_LOCK:
            tree = loadorinittree(self.db_file)
            root = tree.getroot()
            topic_el = Findtopic(root, topic)
            if topic_el is None:
                return {"ok": False, "error": f"Topic '{topic}' not found on {self.self_url}."}
            data = topictodict(topic_el)
        return {"ok": True, "data": data}

    def ADDnote(self, topic: str, text: str, timestamp: str = "", replicate: bool = True) -> Dict[str, Any]:
        #If the topic does not exist, it is created.
        #If replicate=True, the note is also forwarded to peer servers.
        topic = Makesafe(topic)
        text = Makesafe(text)
        timestamp = Makesafe(timestamp) or Timenow()
        if not topic:
            return {"ok": False, "error": "Cannot be empty."}
        if not text:
            return {"ok": False, "error": "Cannot be empty."}
        with DB_LOCK:
            tree = loadorinittree(self.db_file)
            root = tree.getroot()
            topic_el = Findtopic(root, topic)
            if topic_el is None:
                topic_el = ET.SubElement(root, "topic", {"name": topic})
            #generates a simple note name
            note_no = len(topic_el.findall("note")) + 1
            first_words = " ".join(text.split()[:5])
            note_name = f"{first_words} {note_no:02d}".strip()
            note_el = ET.SubElement(topic_el, "note", {"name": note_name})
            t_el = ET.SubElement(note_el, "text")
            t_el.text = f" {text} "
            ts_el = ET.SubElement(note_el, "timestamp")
            ts_el.text = f" {timestamp} "
            savecurrenttree(tree, self.db_file)
        replication_report = []
        if replicate and self.peer_urls:
            #Sends the same note to peer servers
            for peer in self.peer_urls:
                res = RPCcall(peer, "ADDnote", topic, text, timestamp, False)
                replication_report.append({
                    "peer": peer,
                    "ok": bool(res.get("ok")),
                    "error": res.get("error", ""),
                })
        return {
            "ok": True,
            "server": self.self_url,
            "topic": topic,
            "note_name": note_name,
            "timestamp": timestamp,
            "replication": replication_report,
        }

    def wikipediasearch(self, term: str, limit: int = 5) -> Dict[str, Any]:
        #calls the separate wiki RPC service to search Wikipedia
        term = Makesafe(term)
        if not term:
            return {"ok": False, "error": "Search term cannot be empty."}
        res = RPCcall(self.wiki_rpc_url, "opensearch", term, int(limit))
        if not res.get("ok"):
            return {"ok": False, "error": f"Wiki service failed: {res.get('error', 'unknown error')}"}
        return res

    def appendwikitotopic(self, topic: str, term: str) -> Dict[str, Any]:
        #Searches Wikipedia and saves the top result
        topic = Makesafe(topic)
        term = Makesafe(term)
        if not topic:
            return {"ok": False, "error": "Topic cannot be empty."}
        if not term:
            return {"ok": False, "error": "Search cannot be empty."}
        search = self.wikipediasearch(term, 1)
        if not search.get("ok"):
            return search
        results = search.get("results", [])
        if not results:
            return {"ok": False, "error": f"No results for '{term}'."}
        top = results[0]
        title = top.get("title", term)
        url = top.get("url", "")
        desc = top.get("description", "")
        note_text = f"Wikipedia: {title}\nLink: {url}"
        if desc:
            note_text += f"\nSummary: {desc}"
        return self.ADDnote(topic, note_text, Timenow(), True)

def main():
    host = "0.0.0.0"
    port = 8000
    wiki_rpc = "http://127.0.0.1:9000"
    peers: List[str] = []
    if len(sys.argv) >= 2:
        port = int(sys.argv[1])
    if len(sys.argv) >= 3:
        wiki_rpc = sys.argv[2]
    if len(sys.argv) >= 4:
        peers = [p.strip() for p in sys.argv[3].split(",") if p.strip()]
    self_url = f"http://127.0.0.1:{port}"
    db_file = f"notebook_{port}.xml"
    #Starts XML-RPC server, registers NotebookServer for remote calls
    server = ThreadedXMLRPCServer((host, port), allow_none=True, logRequests=True)
    server.register_introspection_functions()
    server.register_instance(
        NotebookServer(
            db_file=db_file,
            wiki_rpc_url=wiki_rpc,
            peer_urls=peers,
            self_url=self_url
        )
    )
    print(f"Notebook running at http://{host}:{port}")
    print(f"DB file: {os.path.abspath(db_file)}")
    print(f"Wiki RPC: {wiki_rpc}")
    print(f"Peers  : {peers}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nNotebook server shutting down...")
if __name__ == "__main__":
    main()
from .common import table, item_rows
def write_sources_and_exceptions(ws, documents):
    table(ws, ["ID","Name","Type","Version","Date","Owner","Confidentiality","Checksum","Ingested","Retrieved","Source label","Source URL"],
          item_rows(documents,["id","file_name","doc_type","version_no","version_date","source_owner","confidentiality","sha256","ingested_at","retrieved_at","source_label","source_url_text"]))
def write_exceptions(ws, exceptions):
    table(ws, ["Type","Field","Period","Severity","Materiality","Message","Sources","Status"],
          item_rows(exceptions,["type","field_key","period_label","severity","materiality","message","source_refs_json","status"]))

from .common import table, item_rows
def write_extracted_data(ws, fields):
    table(ws, ["Field","Value","Unit","Period","Source","Page","Confidence","Status","Reviewer","Retrieved","Source excerpt"],
          item_rows(fields, ["field_key","value","unit","period","document_id","page","confidence","status","reviewer","retrieved_at","excerpt"]))

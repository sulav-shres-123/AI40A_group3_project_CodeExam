# line 15
from app.services.roster import RosterError, enroll, parse_roster

# lines 154–176
def upload_roster(self, class_id):
        """US-07: enroll a class from an uploaded CSV. Admins only (route decorator)."""
        school_class, failure = _find_class(class_id)
        if failure:
            return failure

        upload = request.files.get("file")
        if upload is None or not upload.filename:
            return error("Choose a CSV file to upload.", fields={"file": "Choose a CSV file."})
        if not upload.filename.lower().endswith(".csv"):
            return error("Upload a .csv file.", fields={"file": "Upload a .csv file."})
        try:
            # utf-8-sig drops the BOM that Excel puts at the start of a saved CSV.
            text = upload.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            return error("The file must be UTF-8 text.",
                         fields={"file": "The file must be UTF-8 text."})
        try:
            rows = parse_roster(text)
        except RosterError as problem:
            return error(str(problem), fields={"file": str(problem)})

        return jsonify(enroll(school_class, rows, g.user.id))
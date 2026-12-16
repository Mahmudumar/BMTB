from flask import Flask, request, jsonify


app = Flask(__name__)


@app.route('/api/get-all-note-titles', methods=['GET'])
def get_all_note_titles():
    # Handle GET requests
    import note_app
    if request.method == 'GET':
        # We would add authentication here
        data = {
            "status": "success", "data": note_app.readonly_all_note_titles()
        }
        return jsonify(data)


@app.route('/api/get-note/<auth_key>/<note_id>', methods=['GET'])
def get_note_content_by_id(auth_key, note_id):
    # Handle GET requests
    import note_app
    if request.method == 'GET':
        # We would add authentication here
        if auth_key:

            data = {
                "status": "success", "data": note_app.readonly_get_specific_note(note_id)
            }
            print(jsonify(data))

        return jsonify(data)


@app.route("/")
def home():
    return "<h1>You are in BMTB API, tread carefully. " \
    "Ask user for permissions before accessing my content</h1>"


if __name__ == '__main__':
    app.run(host="localhost", port=21320)
    pass

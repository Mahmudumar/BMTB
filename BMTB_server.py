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
def get_note_content_by_id(auth_key,note_id):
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


if __name__ == '__main__':
    app.run(debug=True,port=50122)
    pass


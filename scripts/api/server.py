from flask import Flask, request, jsonify
from importlib import import_module

app = Flask(__name__)

# Define a dictionary to store data for demonstration
data = {"status": "success", "message": "Data received successfully"}

@app.route('/api/bmtb', methods=['GET', 'POST'])
def bmtb():
    # Handle GET requests
    if request.method == 'GET':
        return jsonify(data)
    # Handle POST requests
    elif request.method == 'POST':
        # Process the data received from the client
        request_data = request.get_json()
        # Example: Get information from a database or some data source
        response = {"status": "success", "message": "Data received successfully"}
        return jsonify(response)

if __name__ == '__main__':
    app.run(debug=True)
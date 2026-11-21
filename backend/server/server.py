from flask import Flask, request

__name__ = "__main__"

app = Flask(__name__)



@app.route('/readings', methods=['POST'])
def hello_world():
    if request.method == 'POST':
        data = request.get_json()

        ack = {
            "sample_interval": 0.5,
            "buffer_size": 10,
            "height_asl": 15.0,
            "led": "WORKING"
        }

        return ack, 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)

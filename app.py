from flask import Flask, render_template, request, redirect, flash, session
from flask_moment import Moment
from flask_cors import CORS
from bson.objectid import ObjectId
import pymongo
import time
from datetime import datetime
import certifi
uri = "mongodb+srv://zahaanbatliboi:6rlwOJTWbstjuEDA@cluster0.jxt8hhc.mongodb.net/?retryWrites=true&w=majority"
cluster = pymongo.MongoClient(uri,tlsCAFile=certifi.where())
db = cluster["OneStopShop"]
app=Flask(__name__)
CORS(app)
app.secret_key="hgsyafdysg"
moment=Moment(app)

@app.route('/api/add-account', methods=['POST'])

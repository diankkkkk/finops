# Databricks notebook source
from random import random
from time import sleep

sleep_duration = (random() * 10 + 5)
sleep(sleep_duration)
print(sleep_duration)

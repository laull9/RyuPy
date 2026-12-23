import __main__
owner = __main__.__dict__
seen = owner["started"]
ready = "finished" in owner

# Ordinary imported source. No event loop, decorator, closure or class cell.
import keeper
from pause import Pause

generation = len(keeper.handles) + 1
state = generation * 100
events = []


def stamp():
    keeper.definitions.append((generation, state))
    return state


async def start(ticket, captured=stamp()):
    before = state
    events.append(("enter", captured, ticket[0], before))
    try:
        response = await Pause()
        return (generation, captured, ticket[0], before, state, response)
    finally:
        events.append(("cleanup", ticket[0], state))


def publish(value):
    global state
    state = value


keeper.handles.append((start, publish, events))
if generation == 1 and keeper.fail:
    raise keeper.failure

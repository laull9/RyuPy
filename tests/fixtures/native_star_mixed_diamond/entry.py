import planet
print(planet.One().pair(),planet.Two().parts(),planet.Token().value(),planet.tag)
print(planet.Alias is planet.One,planet.two.Token is planet.leaf.Token,planet.two.Alias is planet.one.One, planet.namespace() is planet.__dict__)

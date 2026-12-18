from federated import local_train, federated_average

h1 = local_train("Apollo Hospital", 500, 1)
h2 = local_train("AIIMS", 700, 2)
h3 = local_train("Mayo Clinic", 1000, 3)

global_model = federated_average([h1, h2, h3])

print("\nGlobal Model:")
print(global_model)


"""Manual encryption round-trip diagnostic using sample, non-user data only."""

import base64

from scripts.password_manager import Cryptography

a = Cryptography()

DEK = a.generate_new_DEK()

# Diagnostic output only; never reuse this generated DEK in a real vault.
salt = a.generate_salt()
salt_stored = base64.urlsafe_b64encode(salt)

password = "12345"

KEK = a.derive_KEK(password, salt)

# Diagnostic representation of the salt; real vault configuration is persisted by PasswordManager.
encDEK = a.encrypt_DEK(KEK, DEK)

print(f"Data Encryption Key: {DEK}")
print(f"Master Password: {password}")
print(f"Salt: {salt}")
print(f"Stored Salt:{salt_stored}")
# The KEK is derived from the sample password and salt to wrap the DEK.
print(f"Key Encryption Key: {KEK}")


note = "Hello there"
print()
print(f"Note: {note}")

# Diagnostic ciphertext only; this script must never receive user note content.
encrypted_note = a.encrypt_note(DEK, note)


# print(f"Encrypting note to: {encrypted_note}")
print("Encrypted note")
print()


# print(f"Final Encrypted DEK : {encDEK}")
print("Encrypted DEK: Safe to store encDEK")


# decrypting the encDEK

print("DECRYPTION")
print(f"Using stored salt: {salt_stored}")
got_salt = base64.urlsafe_b64decode(salt_stored)
print(f"Back to original: {got_salt}")

KEK2 = a.derive_KEK(password, got_salt)
print(f"Derived KEK from stored salt: {KEK2}")
decrypted_DEK = a.decrypt_DEK(KEK2, encDEK)

print(f"Decrypted DEK: {decrypted_DEK}")
print()
print(f"Encrypted Note: {encrypted_note}")
dec_note = a.decrypt_note(decrypted_DEK, encrypted_note)
print(f"Decrypting note back to: {dec_note}")
print()

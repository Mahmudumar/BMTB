The API will be contacted by the other apps in the ecosystem, readonly is allowed for now, of ONLY the note titles of each note provided that note is not locked (locking specific notes is coming soon)


## Get all notes

**/api/get-all-note-titles**: Get all the notes in the database. This for now, requires no authentication until locking notes feature arrives. This means any offline app that makes a request to this endpoint, will automatically have an idea of the kind of notes that User writes. This endpoint is left open and unencrypted for internal inexpensive search purposes, and because the AI brain will have an idea of what the user asks in terms of what User needs.

## Get a particular Note


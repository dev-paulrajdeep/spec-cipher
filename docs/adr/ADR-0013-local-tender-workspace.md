# ADR-0013 · Local tender workspace

Large PDF runs need to make progress independently of a browser request. The workspace stores the uploaded copy and SQLite checkpoints outside the checkout by default.
Each completed page or clause commits in its own transaction. Reopening the workspace resumes unfinished work against the original release. A SQLite lock in a separate file coordinates workers without blocking reads during OCR or inference.
The synchronous document API keeps its existing limits. Extending that endpoint would require clients to hold a connection and retry the full upload on failure.
The OCR interface does not provide confidence scores. OCR text stays in review until confirmed, and bilingual pairs with matching signatures still require comparison because numerical checks cannot establish meaning.

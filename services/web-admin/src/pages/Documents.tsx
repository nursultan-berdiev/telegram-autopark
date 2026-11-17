import DocumentList from "../components/DocumentList";

// Вкладка «Общие документы» в настройках: видны всем водителям. Документы
// конкретной машины — на её странице.
export default function Documents() {
  return (
    <DocumentList
      carId={null}
      title="Общие документы парка"
      hint={<p className="muted hint">Видны всем водителям в боте. Документы конкретной машины — на её странице.</p>}
    />
  );
}

// Анкета водителя на его странице: каждый блок правится на месте своим карандашом.
import { api } from "../../lib/api";
import { useCan } from "../../lib/auth";
import { dayStr, expiry, toInput, toPatch, type Kind } from "../../lib/fields";
import type { Driver, DriverDocument, DriverOverview } from "../../lib/types";
import { DocPhotos, ReadByAi } from "./DocPhotos";
import { DriverSelfie } from "../CarPhoto";
import { EditTools, InlineError, Row, useInline } from "../Inline";
import PhotoSwap from "../PhotoSwap";
import { Card } from "../ui";

type Key = keyof Driver;

const KINDS: Record<string, Kind> = {
  birth_date: "date",
  passport_issued_on: "date",
  passport_expires_on: "date",
  license_issued_on: "date",
  license_expires_on: "date",
};

function useBlock(driver: Driver, keys: Key[], onSaved: () => void) {
  return useInline(Object.fromEntries(keys.map((k) => [k, toInput(driver[k])])), async (changed) => {
    await api.patch(`/drivers/${driver.id}`, toPatch(changed, KINDS));
    onSaved();
  });
}

// Срок документа цветом: истёк — красный, меньше месяца — жёлтый. Пусто → null («не указано»).
function expiryView(iso: string | null) {
  const e = expiry(iso);
  return e ? <span className={`tone-${e.tone}`}>{e.text}</span> : null;
}

function age(iso: string | null): string {
  if (!iso) return "";
  const b = new Date(`${iso}T00:00:00`);
  const now = new Date();
  let years = now.getFullYear() - b.getFullYear();
  if (now.getMonth() < b.getMonth() || (now.getMonth() === b.getMonth() && now.getDate() < b.getDate())) years -= 1;
  return `${dayStr(iso)} · ${years} лет`;
}

export function Identity({ drv, driver, onSaved }: { drv: DriverOverview; driver: Driver; onSaved: () => void }) {
  const can = useCan("drivers");
  const ed = useBlock(driver, ["full_name", "birth_date", "phone", "inn", "address", "emergency_contact", "note"], onSaved);
  return (
    <Card title="Личные данные" className={ed.editing ? "editing" : undefined} actions={<EditTools ed={ed} can={can} label="Изменить личные данные" />}>
      <div className="driver-id">
        <PhotoSwap
          className="driver-selfie"
          can={can}
          label={drv.has_selfie ? "Заменить фото водителя" : "Загрузить фото водителя"}
          upload={(file) => api.upload(`/drivers/${driver.id}/selfie`, file)}
          onDone={onSaved}
        >
          <DriverSelfie id={drv.id} name={drv.full_name} hasSelfie={drv.has_selfie} rev={drv.selfie_rev} />
        </PhotoSwap>
        <dl className="facts-list">
          <Row ed={ed} label="ФИО" name="full_name" view={driver.full_name} autoFocus />
          <Row ed={ed} label="Дата рождения" name="birth_date" type="date" view={age(driver.birth_date)} />
          <Row ed={ed} label="Телефон" name="phone" view={driver.phone ? <a href={`tel:${driver.phone}`}>{driver.phone}</a> : null} />
          <Row ed={ed} label="ИНН / ПИН" name="inn" view={driver.inn} />
          <Row ed={ed} label="Адрес" name="address" type="textarea" view={driver.address} />
          <Row ed={ed} label="Экстренный контакт" name="emergency_contact" placeholder="Кто и телефон" view={driver.emergency_contact} />
          <Row ed={ed} label="Заметка" name="note" type="textarea" view={driver.note ? <span className="pre-line">{driver.note}</span> : null} />
          <Row ed={ed} label="Telegram ID" view={driver.tg_user_id} lock="По нему бот узнаёт водителя — не меняется" />
          <Row
            ed={ed}
            label="В парке"
            view={
              <>
                с {dayStr(drv.hired_at)}
                {drv.fired_at && <span className="tone-muted"> · уволен {dayStr(drv.fired_at)}</span>}
              </>
            }
            lock="Дата регистрации в боте; увольнение — кнопкой в шапке"
          />
        </dl>
      </div>
      <InlineError ed={ed} />
    </Card>
  );
}

export function Passport({ driver, docs, onSaved, onDocsChanged }: { driver: Driver; docs: DriverDocument[]; onSaved: () => void; onDocsChanged: () => void }) {
  const can = useCan("drivers");
  const ed = useBlock(driver, ["passport_number", "passport_issued_by", "passport_issued_on", "passport_expires_on"], onSaved);
  return (
    <Card title="Паспорт" className={ed.editing ? "editing" : undefined} actions={<EditTools ed={ed} can={can} label="Изменить паспортные данные" />}>
      <dl className="facts-list">
        <Row ed={ed} label="Серия и номер" name="passport_number" placeholder="например, ID1234567" view={driver.passport_number} autoFocus />
        <Row ed={ed} label="Кем выдан" name="passport_issued_by" placeholder="например, МКК 211041" view={driver.passport_issued_by} />
        <Row ed={ed} label="Дата выдачи" name="passport_issued_on" type="date" view={dayStr(driver.passport_issued_on)} />
        <Row ed={ed} label="Действителен" name="passport_expires_on" type="date" view={expiryView(driver.passport_expires_on)} />
      </dl>
      <InlineError ed={ed} />
      <DocPhotos driverId={driver.id} group="passport" docs={docs} onChanged={onDocsChanged} />
      <ReadByAi driver={driver} group="passport" docs={docs} onApplied={onSaved} />
    </Card>
  );
}

export function License({ driver, docs, onSaved, onDocsChanged }: { driver: Driver; docs: DriverDocument[]; onSaved: () => void; onDocsChanged: () => void }) {
  const can = useCan("drivers");
  const ed = useBlock(driver, ["license_number", "license_categories", "license_issued_on", "license_expires_on"], onSaved);
  return (
    <Card title="Водительское удостоверение" className={ed.editing ? "editing" : undefined} actions={<EditTools ed={ed} can={can} label="Изменить данные удостоверения" />}>
      <dl className="facts-list">
        <Row ed={ed} label="Номер" name="license_number" view={driver.license_number} autoFocus />
        <Row ed={ed} label="Категории" name="license_categories" placeholder="например, B, C" view={driver.license_categories} />
        <Row ed={ed} label="Выдано" name="license_issued_on" type="date" view={dayStr(driver.license_issued_on)} />
        <Row ed={ed} label="Действует" name="license_expires_on" type="date" view={expiryView(driver.license_expires_on)} />
      </dl>
      <InlineError ed={ed} />
      <DocPhotos driverId={driver.id} group="license" docs={docs} onChanged={onDocsChanged} />
      <ReadByAi driver={driver} group="license" docs={docs} onApplied={onSaved} />
    </Card>
  );
}

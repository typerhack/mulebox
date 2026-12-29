// Which relay a code is about to open, right above the field for it (M36.4): its name and its address, as a name is
// changed with no code. Only where there are several; the address shown here is the one that is sent with the code.

export const WhichRelay = ({ name, host }: { name: string; host?: string | null }) => (
  <p className="text-sm wrap-anywhere">This code opens the relay <b className="font-semibold">{name}</b>{host && host !== name && <> at <span className="font-mono">{host}</span></>}.</p>
);

// Plain-language summary of a PAD-US protected-area feature for the tap popup (owner item O3). Codes from the
// PAD-US data dictionary (USGS Gap Analysis Project); a code not listed here is shown as it is.
const AGENCY = {
  NPS: 'National Park Service', USFS: 'Forest Service', BLM: 'Bureau of Land Management',
  FWS: 'Fish and Wildlife Service', USBR: 'Bureau of Reclamation', DOD: 'Department of Defense',
  NRCS: 'Natural Resources Conservation Service', NOAA: 'NOAA', BOEM: 'Bureau of Ocean Energy Management',
  USACE: 'Army Corps of Engineers', TVA: 'Tennessee Valley Authority', DOE: 'Department of Energy',
  ARS: 'Agricultural Research Service', OTHF: 'Other federal',
  SDOL: 'State land department', SFW: 'State fish and wildlife', SPR: 'State parks and recreation',
  SDC: 'State conservation department', SDNR: 'State natural resources department', SLB: 'State land board',
  OTHS: 'Other state', CNTY: 'County', CITY: 'City', RWD: 'Regional water district', REG: 'Regional agency',
  UNKL: 'Other local government', NGO: 'Non-profit', PVT: 'Private', TRIB: 'Tribal', JNT: 'Joint', UNK: 'Unknown',
  DESG: 'Designation only (ownership not given)',
};
const TYPE = { FED: 'federal', STAT: 'state', LOC: 'local', DIST: 'district', JNT: 'joint', NGO: 'non-profit',
  PVT: 'private', TRIB: 'tribal', UNK: 'unknown', DESG: 'designation' };
const ACCESS = { OA: 'Open to the public', RA: 'Restricted access (permit, season or hours)',
  XA: 'Closed to the public', UK: 'Access unknown' };
const DESIGNATION = {
  NP: 'National Park', NM: 'National Monument', NF: 'National Forest', NG: 'National Grassland',
  NWR: 'National Wildlife Refuge', NRA: 'National Recreation Area', WA: 'Wilderness Area',
  WSA: 'Wilderness Study Area', MPA: 'Marine Protected Area', SP: 'State Park', SREC: 'State Recreation Area',
  SCA: 'State Conservation Area', LP: 'Local Park', LREC: 'Local Recreation Area', LCA: 'Local Conservation Area',
  REA: 'Research or Educational Area', HCA: 'Historic or Cultural Area', ACC: 'Access Area',
  FOTH: 'Other federal designation', SOTH: 'Other state designation', LOTH: 'Other local designation',
};

const who = (code, type) => {
  const name = AGENCY[code] || code;
  const t = TYPE[type];
  return t && name && !name.toLowerCase().includes(t) ? `${name} (${t})` : name;
};

// [[label, value], ...] for a feature of source-layer "protected", or null for anything else.
export function summary(sourceLayer, p) {
  if (sourceLayer !== 'protected' || !p) return null;
  const rows = [];
  if (p.designation) rows.push(['Type', DESIGNATION[p.designation] || p.designation]);
  if (p.owner) rows.push(['Owner', who(p.owner, p.own_type)]);
  if (p.manager) rows.push(['Manager', who(p.manager, p.mang_type)]);
  if (p.access) rows.push(['Access', ACCESS[p.access] || p.access]);
  if (p.feat_class === 'easement') rows.push(['Note', 'Conservation easement: usually private land, no public access implied']);
  return rows;
}

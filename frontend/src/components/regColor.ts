// Regulator colours, all from the Hexaware palette.
const REG_COLOR: Record<string, string> = { RBI: '#3C2CDA', SEBI: '#1D86FF', IRDAI: '#14CBDE', MeitY: '#EA9D00' }
export const regColor = (r: string) => REG_COLOR[r] ?? '#8088A7'

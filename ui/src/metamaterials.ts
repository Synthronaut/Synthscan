// LIVE 13468618, Game2.dcb crafting blueprint inputs per unit.
export const metaCosts: Record<string, (n: number) => string> = {
  'Metamaterial Test #146': n => `${n} SCU Stileron (Q700+) + ${n} SCU Ouratite (Q700+)`,
  'Metamaterial Test #152': n => `${6*n} SCU Titanium (Q700+) + ${2*n} SCU Riccite (Q700+) + ${4*n} Yormandi Eyes`,
  'Metamaterial Test #173': n => `${10*n} SCU Savrilium (Q600+) + ${8*n} SCU WiDoW + ${4*n} Pouchweed`,
  'Metamaterial Test #188': n => `${n} Carinite (Pure) + (${4*n} SCU Elespo or ${4*n} Valakkar Fangs (Apex))`,
};

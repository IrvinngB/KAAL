//! PRNG SplitMix64 con la misma API que usa el motor Python (`random`).
//!
//! `random()`, `uniform()`, `choice()` y `choices()` replican exactamente la
//! lógica de `bench/sim_py.py::SplitMix64` para que las partidas sean idénticas
//! con la misma semilla.

#[derive(Debug, Clone)]
pub struct SplitMix64 {
    state: u64,
}

impl SplitMix64 {
    pub fn new(seed: u64) -> Self {
        Self { state: seed }
    }

    #[inline]
    pub fn next_u64(&mut self) -> u64 {
        self.state = self.state.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.state;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    /// Flotante uniforme en [0, 1) con 53 bits, igual que CPython.
    #[inline]
    pub fn random(&mut self) -> f64 {
        (self.next_u64() >> 11) as f64 * (1.0 / (1u64 << 53) as f64)
    }

    #[inline]
    pub fn uniform(&mut self, a: f64, b: f64) -> f64 {
        a + (b - a) * self.random()
    }

    /// Índice aleatorio en [0, n).
    #[inline]
    pub fn choice_idx(&mut self, n: usize) -> usize {
        (self.random() * n as f64) as usize
    }

    /// Igual que `random.choices(pop, weights, k=1)`: acumulado + bisect_right.
    pub fn choices_idx(&mut self, weights: &[f64]) -> usize {
        let mut cum = [0.0f64; 16];
        let mut acc = 0.0;
        for (i, w) in weights.iter().enumerate() {
            acc += w;
            cum[i] = acc;
        }
        let n = weights.len();
        let total = cum[n - 1] + 0.0;
        let x = self.random() * total;
        let hi = n - 1;
        let mut i = 0;
        while i < hi && cum[i] <= x {
            i += 1;
        }
        i
    }
}

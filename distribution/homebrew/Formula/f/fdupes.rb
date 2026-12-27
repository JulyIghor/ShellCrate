class Fdupes < Formula
  desc "Identify or delete duplicate files"
  homepage "https://github.com/adrianlopezroche/fdupes"
  url "https://github.com/adrianlopezroche/fdupes/releases/download/v2.5.2/fdupes-2.5.2.tar.gz"
  sha256 "6348b11315381125360a8b9d212926de696142066bd1ddd3fd88cd080d13a18f"
  license "MIT"
  version_scheme 1

  depends_on "pcre2"

  uses_from_macos "ncurses"
  uses_from_macos "sqlite"

  deny_network_access!

  def install
    system "./configure", *std_configure_args.reject { |s| s["--disable-debug"] }
    system "make"
    system "make", "install"
  end

  test do
    touch "a"
    touch "b"

    dupes = shell_output("#{bin}/fdupes .").strip.split("\n").sort
    assert_equal ["./a", "./b"], dupes
  end
end

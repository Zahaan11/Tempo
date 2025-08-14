document.getElementById("loginBtn").onclick = async () => {
    const res = await fetch("http://localhost:5000/api/login-url", {
      credentials: "include"
    });
    const { url } = await res.json();
    window.location.href = url;
  };
  